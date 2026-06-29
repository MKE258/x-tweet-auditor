#!/usr/bin/env python3
"""X Official API Safe Delete Tool.

Uses the official X API v2 DELETE /2/tweets/:id endpoint.
Authentication via OAuth 1.0a (HMAC-SHA1 signature).

Safety guarantees:
  - Default mode is dry-run (preview only, no deletion).
  - Must pass --execute explicitly to perform real deletions.
  - Skips tweets created within the last 7 days.
  - Skips tweets matching AI/workflow keyword safelist.
  - Stops immediately on 429 (rate limit), 401 or 403 (auth errors).
  - Logs every action; progress and failures are persisted to state/.
"""

import argparse
import hashlib
import hmac
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
LOGS_DIR = SCRIPT_DIR / "logs"
STATE_DIR = SCRIPT_DIR / "state"
PROGRESS_FILE = STATE_DIR / "progress.json"
FAILED_FILE = STATE_DIR / "failed.json"

DELETE_ENDPOINT = "https://api.twitter.com/2/tweets/{tweet_id}"

# Tweets containing any of these keywords (case-insensitive) will NOT be
# deleted, regardless of their presence in the source list.
SAFELIST_KEYWORDS = [
    "AI", "Codex", "Claude", "Gemini", "Agent", "Workflow", "MCP",
    "n8n", "Cursor", "自动化", "工作流",
]

# Compile a single regex for efficient matching.
_SAFELIST_PATTERN = re.compile(
    "|".join(re.escape(kw) for kw in SAFELIST_KEYWORDS),
    re.IGNORECASE,
)

# Tweets younger than this many days are protected from deletion.
PROTECT_DAYS = 7

# Random delay range (seconds) between delete requests.
DELAY_MIN = 5
DELAY_MAX = 15

# Default batch size.
DEFAULT_LIMIT = 20

# ---------------------------------------------------------------------------
# OAuth 1.0a helpers (same pattern as x-article-draft)
# ---------------------------------------------------------------------------


def _percent_encode(s: str) -> str:
    return urllib.parse.quote(str(s), safe="")


def _oauth_signature(
    method: str,
    url: str,
    params: dict,
    consumer_secret: str,
    token_secret: str,
) -> str:
    sorted_params = "&".join(
        f"{_percent_encode(k)}={_percent_encode(v)}"
        for k, v in sorted(params.items())
    )
    base_string = (
        f"{method.upper()}&{_percent_encode(url)}&{_percent_encode(sorted_params)}"
    )
    signing_key = f"{_percent_encode(consumer_secret)}&{_percent_encode(token_secret)}"
    sig = hmac.new(
        signing_key.encode(), base_string.encode(), hashlib.sha1
    ).digest()
    import base64

    return base64.b64encode(sig).decode()


def _oauth_header(
    method: str,
    url: str,
    consumer_key: str,
    consumer_secret: str,
    access_token: str,
    access_token_secret: str,
) -> str:
    import uuid

    oauth_params = {
        "oauth_consumer_key": consumer_key,
        "oauth_nonce": uuid.uuid4().hex,
        "oauth_signature_method": "HMAC-SHA1",
        "oauth_timestamp": str(int(time.time())),
        "oauth_token": access_token,
        "oauth_version": "1.0",
    }
    sig = _oauth_signature(
        method, url, oauth_params, consumer_secret, access_token_secret
    )
    oauth_params["oauth_signature"] = sig
    header_parts = ", ".join(
        f'{_percent_encode(k)}="{_percent_encode(v)}"'
        for k, v in sorted(oauth_params.items())
    )
    return f"OAuth {header_parts}"


# ---------------------------------------------------------------------------
# Credential loading
# ---------------------------------------------------------------------------


def load_credentials() -> dict:
    """Load OAuth 1.0a credentials from environment variables."""
    env_path = SCRIPT_DIR / ".env"
    if env_path.exists():
        with open(env_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    k, v = line.split("=", 1)
                    k_clean = k.strip()
                    if k_clean not in os.environ:
                        os.environ[k_clean] = v.strip()

    keys = {
        "X_CONSUMER_KEY": os.environ.get("X_CONSUMER_KEY", ""),
        "X_CONSUMER_SECRET": os.environ.get("X_CONSUMER_SECRET", ""),
        "X_ACCESS_TOKEN": os.environ.get("X_ACCESS_TOKEN", ""),
        "X_ACCESS_TOKEN_SECRET": os.environ.get("X_ACCESS_TOKEN_SECRET", ""),
    }
    missing = [k for k, v in keys.items() if not v]
    if missing:
        print(f"错误：缺少环境变量或 .env 配置: {', '.join(missing)}", file=sys.stderr)
        print("请在 .env 文件中设置或通过 export 设置。", file=sys.stderr)
        sys.exit(1)
    return keys


# ---------------------------------------------------------------------------
# Data loading & filtering
# ---------------------------------------------------------------------------


def load_source(source_path: str) -> list[dict]:
    """Load the delete list JSON file."""
    with open(source_path, encoding="utf-8") as f:
        data = json.load(f)
    items = data if isinstance(data, list) else data.get("items", [])
    if not items:
        print("错误：源文件为空或格式不正确。", file=sys.stderr)
        sys.exit(1)
    return items


def is_protected_by_keyword(text: str) -> bool:
    """Return True if the text contains any safelist keyword."""
    return bool(_SAFELIST_PATTERN.search(text))


def is_protected_by_age(tweet_id: str) -> bool:
    """Return True if the tweet was created within the last PROTECT_DAYS days.

    Twitter snowflake IDs encode a timestamp. We extract it to determine age
    without needing an API call.
    """
    try:
        # Twitter epoch: 2010-11-04T01:42:54.657Z = 1288834974657 ms
        twitter_epoch_ms = 1288834974657
        timestamp_ms = (int(tweet_id) >> 22) + twitter_epoch_ms
        created = datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc)
        now = datetime.now(tz=timezone.utc)
        age_days = (now - created).total_seconds() / 86400
        return age_days < PROTECT_DAYS
    except (ValueError, OverflowError):
        # If we can't parse the ID, protect by default.
        return True


def filter_items(
    items: list[dict], offset: int, limit: int
) -> tuple[list[dict], list[dict]]:
    """Return (to_delete, skipped) after applying offset, limit, and filters."""
    sliced = items[offset : offset + limit]
    to_delete = []
    skipped = []
    for item in sliced:
        text = item.get("text", "")
        tweet_id = str(item.get("id", ""))
        reason = None
        if is_protected_by_age(tweet_id):
            reason = "7 天内内容"
        elif is_protected_by_keyword(text):
            reason = f"匹配保护关键词"
        if reason:
            skipped.append({**item, "_skip_reason": reason})
        else:
            to_delete.append(item)
    return to_delete, skipped


# ---------------------------------------------------------------------------
# State management
# ---------------------------------------------------------------------------


def load_progress() -> dict:
    if PROGRESS_FILE.exists():
        with open(PROGRESS_FILE, encoding="utf-8") as f:
            return json.load(f)
    return {"offset": 0, "deleted": 0, "skipped": 0, "last_run": None}


def save_progress(progress: dict):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with open(PROGRESS_FILE, "w", encoding="utf-8") as f:
        json.dump(progress, f, indent=2, ensure_ascii=False)


def append_failed(entry: dict):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    failed = []
    if FAILED_FILE.exists():
        with open(FAILED_FILE, encoding="utf-8") as f:
            failed = json.load(f)
    failed.append(entry)
    with open(FAILED_FILE, "w", encoding="utf-8") as f:
        json.dump(failed, f, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------


def get_log_path() -> Path:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    return LOGS_DIR / f"delete_{ts}.log"


def log(log_file, message: str):
    ts = datetime.now().isoformat()
    line = f"[{ts}] {message}"
    print(line)
    if log_file:
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(line + "\n")


# ---------------------------------------------------------------------------
# Delete via official API
# ---------------------------------------------------------------------------


def delete_tweet(tweet_id: str, creds: dict) -> tuple[bool, int, str]:
    """Delete a single tweet via official X API v2.

    Returns (success, status_code, response_body).
    """
    url = DELETE_ENDPOINT.format(tweet_id=tweet_id)
    auth_header = _oauth_header(
        "DELETE",
        url,
        creds["X_CONSUMER_KEY"],
        creds["X_CONSUMER_SECRET"],
        creds["X_ACCESS_TOKEN"],
        creds["X_ACCESS_TOKEN_SECRET"],
    )
    request = urllib.request.Request(
        url,
        method="DELETE",
        headers={
            "Authorization": auth_header,
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read().decode("utf-8")
            return True, response.status, body
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        return False, e.code, body


# ---------------------------------------------------------------------------
# Main logic
# ---------------------------------------------------------------------------


def print_summary(
    to_delete: list[dict],
    skipped: list[dict],
    total: int,
    offset: int,
    execute: bool,
):
    """Print a human-readable summary before execution."""
    mode = "[!] 正式删除模式" if execute else "[预览] dry-run 模式"
    print(f"\n{'='*60}")
    print(f"  X Official API Safe Delete Tool")
    print(f"  模式: {mode}")
    print(f"  源文件总条目: {total:,}")
    print(f"  当前 offset: {offset}")
    print(f"  本批次范围: {offset} -> {offset + len(to_delete) + len(skipped)}")
    print(f"  待删除: {len(to_delete)} 条")
    print(f"  被保护跳过: {len(skipped)} 条")
    print(f"{'='*60}\n")

    if skipped:
        print("被保护跳过的条目：")
        for item in skipped[:10]:
            text = item.get("text", "")[:60]
            reason = item.get("_skip_reason", "")
            print(f"  [SKIP] [{item.get('id')}] {reason}: {text}")
        if len(skipped) > 10:
            print(f"  ... 还有 {len(skipped) - 10} 条被跳过")
        print()

    if to_delete:
        print("将要删除的条目：")
        for item in to_delete:
            text = item.get("text", "")[:60]
            tweet_type = item.get("type", "未知")
            print(f"  [DEL] [{item.get('id')}] ({tweet_type}) {text}")
        print()


def run(args):
    source_path = args.source
    offset = args.offset
    limit = args.limit
    execute = args.execute

    # Load source data.
    items = load_source(source_path)
    total = len(items)

    if offset >= total:
        print(f"offset ({offset}) 已超出总条目数 ({total})，没有更多内容。")
        return

    # Apply filters.
    to_delete, skipped = filter_items(items, offset, limit)

    # Print summary.
    print_summary(to_delete, skipped, total, offset, execute)

    if not to_delete:
        print("没有待删除的条目。")
        return

    if not execute:
        print("这是 dry-run 模式，不会执行实际删除。")
        print(f"要正式删除，请加上 --execute 参数。")
        return

    # --- Execute mode ---
    creds = load_credentials()
    log_file = get_log_path()
    progress = load_progress()

    log(log_file, f"开始删除，offset={offset}, limit={limit}, 待删除={len(to_delete)}")

    deleted_count = 0
    for i, item in enumerate(to_delete):
        tweet_id = str(item.get("id", ""))
        text_preview = item.get("text", "")[:60]

        log(log_file, f"[{i+1}/{len(to_delete)}] 删除 {tweet_id}: {text_preview}")

        success, status, body = delete_tweet(tweet_id, creds)

        if success:
            deleted_count += 1
            log(log_file, f"  [OK] 成功 (HTTP {status})")
        else:
            log(log_file, f"  [FAIL] 失败 (HTTP {status}): {body[:200]}")

            if status == 429:
                log(log_file, "[STOP] 遇到 429 限流，立即停止。不重试。")
                append_failed(
                    {"id": tweet_id, "status": status, "body": body[:200]}
                )
                break

            if status in (401, 403):
                log(log_file, f"[STOP] 遇到 {status} 权限错误，立即停止。请检查 Token 权限。")
                append_failed(
                    {"id": tweet_id, "status": status, "body": body[:200]}
                )
                break

            # Other errors: record and continue.
            append_failed(
                {"id": tweet_id, "status": status, "body": body[:200]}
            )

        # Random delay between deletions (except after the last one).
        if i < len(to_delete) - 1:
            delay = random.uniform(DELAY_MIN, DELAY_MAX)
            log(log_file, f"  等待 {delay:.1f} 秒...")
            time.sleep(delay)

    # Update progress.
    progress["offset"] = offset + len(to_delete) + len(skipped)
    progress["deleted"] = progress.get("deleted", 0) + deleted_count
    progress["skipped"] = progress.get("skipped", 0) + len(skipped)
    progress["last_run"] = datetime.now().isoformat()
    save_progress(progress)

    log(log_file, f"本次完成: 删除 {deleted_count}/{len(to_delete)}, 跳过 {len(skipped)}")
    log(log_file, f"累计进度: offset={progress['offset']}, 总删除={progress['deleted']}")
    print(f"\n日志已保存: {log_file}")
    print(f"进度已保存: {PROGRESS_FILE}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(
        description="X Official API Safe Delete Tool — 安全删除推文/回复",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 预览前 20 条（dry-run，不删除）
  python x_delete.py --source ../../.tmp_delete_non_ai.json

  # 从 offset 2399 开始预览 50 条
  python x_delete.py --source ../../.tmp_delete_non_ai.json --offset 2399 --limit 50

  # 正式删除（必须显式传入 --execute）
  python x_delete.py --source ../../.tmp_delete_non_ai.json --offset 2399 --limit 20 --execute
        """,
    )
    parser.add_argument(
        "--source",
        required=True,
        help="待删除名单 JSON 文件路径",
    )
    parser.add_argument(
        "--offset",
        type=int,
        default=0,
        help="从第几条开始（默认 0）",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=DEFAULT_LIMIT,
        help=f"本次处理条数（默认 {DEFAULT_LIMIT}）",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        default=False,
        help="正式执行删除（不传此参数则为 dry-run 预览）",
    )

    args = parser.parse_args()
    run(args)


if __name__ == "__main__":
    main()
