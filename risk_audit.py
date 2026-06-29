#!/usr/bin/env python3
"""Risk Audit Scanner for @RealYDT historical tweets.

Scans .tmp_delete_non_ai.json (14,132 items) for risky content across 6 categories.
Outputs a structured JSON report sorted by risk level.
"""

import json
import re
import sys
from pathlib import Path

# Ensure UTF-8 output on Windows
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# ---------------------------------------------------------------------------
# Risk category definitions
# ---------------------------------------------------------------------------

RISK_CATEGORIES = {
    "sensitive_info": {
        "label": "敏感信息泄露",
        "level": "HIGH",
        "patterns": [
            # Passwords / tokens / keys
            r"(?:密码|password|passwd|pwd)\s*[:=：]",
            r"(?:token|cookie|api[_ ]?key|secret|bearer)\s*[:=：]",
            r"(?:sk|pk|api)[-_][a-zA-Z0-9]{20,}",  # API key patterns
            r"(?:授权链接|auth.*url)\s*[:=：]",
            # Actual credential-like strings
            r"[a-zA-Z0-9+/]{40,}={0,2}",  # base64 long strings
            r"ghp_[a-zA-Z0-9]{36}",  # GitHub tokens
            r"sk-[a-zA-Z0-9]{32,}",  # OpenAI keys
            r"xox[bpras]-[a-zA-Z0-9-]+",  # Slack tokens
        ],
        "keywords": [
            "密码是", "password:", "token:", "cookie:", "api_key", "api key",
            "secret_key", "secret:", "bearer ", "授权链接",
            "access_token", "refresh_token", "私钥",
        ],
    },
    "contact_info": {
        "label": "联系方式泄露",
        "level": "HIGH",
        "patterns": [
            r"[a-zA-Z0-9._%+-]+@(?:qq|gmail|163|126|outlook|hotmail|yahoo|sina|sohu)\.\w+",  # email
            r"(?:手机|电话|tel|phone)\s*[:：]?\s*1[3-9]\d{9}",  # phone
            r"(?:微信|wechat|wx)\s*[:：]\s*\S+",  # WeChat ID
            r"1[3-9]\d{9}",  # bare phone numbers
        ],
        "keywords": [
            "我的邮箱", "我的手机", "加我微信", "我的微信", "联系方式",
        ],
    },
    "vpn_gray": {
        "label": "VPN/机场/灰产",
        "level": "MEDIUM",
        "patterns": [],
        "keywords": [
            "机场推荐", "机场链接", "VPN推荐", "科学上网", "梯子推荐",
            "翻墙", "GFW", "共享账号", "共享ID", "灰产",
            "代挂", "刷量", "薅羊毛", "黑产", "暗网",
            "破解版", "盗版", "crack", "keygen",
        ],
        # Exclude false positives like "AI代理" / "智能体代理"
        "exclude_context": ["代理系统", "多代理", "智能体代理", "AI代理", "Agent代理"],
    },
    "self_harm": {
        "label": "自伤/极端表达",
        "level": "HIGH",
        "patterns": [],
        "keywords": [
            "想死", "去死", "自杀", "不想活", "活不下去",
            "唯一的解", "唯一解", "绝望", "了无生趣",
            "跳楼", "割腕", "安乐死",
        ],
        # Exclude false positives like "卡死" / "弄死bug"
        "exclude_context": ["卡死", "弄死", "搞死", "打死也", "死循环", "死锁", "生死"],
    },
    "insult_attack": {
        "label": "辱骂/歧视/人身攻击",
        "level": "MEDIUM",
        "patterns": [],
        "keywords": [
            "傻逼", "脑残", "智障", "弱智", "废物", "人渣", "畜生",
            "滚蛋", "去你妈", "你妈", "操你", "fuck", "shit",
            "贱人", "婊子", "绿茶", "白莲花",
            "黑鬼", "支那", "蝗虫", "低端人口",
        ],
        # Exclude false positives like "回滚"
        "exclude_context": ["回滚", "滚动", "滚轮"],
    },
    "political": {
        "label": "政治/历史/地域争议",
        "level": "MEDIUM",
        "patterns": [],
        "keywords": [
            "习近平", "共产党", "六四", "天安门", "64事件",
            "法轮功", "藏独", "疆独", "港独", "台独",
            "五毛", "小粉红", "翻车新闻", "维尼",
            "反华", "辱华", "抵制日货",
        ],
        "exclude_context": [],
    },
}


def match_category(text: str, cat: dict) -> list[str]:
    """Return list of matched reasons for a given category."""
    reasons = []
    text_lower = text.lower()

    # Check exclude context first
    excludes = cat.get("exclude_context", [])
    
    # Keyword matching
    for kw in cat.get("keywords", []):
        kw_lower = kw.lower()
        if kw_lower in text_lower:
            # Check if it's a false positive via exclude context
            is_excluded = False
            for exc in excludes:
                if exc.lower() in text_lower:
                    is_excluded = True
                    break
            if not is_excluded:
                reasons.append(f"关键词匹配: {kw}")

    # Regex pattern matching
    for pat in cat.get("patterns", []):
        try:
            matches = re.findall(pat, text, re.IGNORECASE)
            if matches:
                # Check excludes
                is_excluded = False
                for exc in excludes:
                    if exc.lower() in text_lower:
                        is_excluded = True
                        break
                if not is_excluded:
                    for m in matches[:3]:  # limit to 3 matches per pattern
                        match_str = m if isinstance(m, str) else str(m)
                        if len(match_str) > 50:
                            match_str = match_str[:50] + "..."
                        reasons.append(f"模式匹配: {match_str}")
        except re.error:
            pass

    return reasons


def compute_risk_level(categories_hit: dict) -> str:
    """Compute overall risk level based on matched categories."""
    levels = [RISK_CATEGORIES[cat]["level"] for cat in categories_hit]
    if "HIGH" in levels:
        return "HIGH"
    if "MEDIUM" in levels:
        return "MEDIUM"
    return "LOW"


def main():
    source_path = Path("d:/360MoveData/Users/Admin/Documents/RealYDT OS/.tmp_delete_non_ai.json")
    output_path = Path("d:/360MoveData/Users/Admin/Documents/RealYDT OS/tools/x-official-api-delete/risk_audit_report.json")

    print(f"Loading source: {source_path}")
    with open(source_path, encoding="utf-8") as f:
        data = json.load(f)
    items = data["items"] if isinstance(data, dict) else data
    print(f"Total items to scan: {len(items)}")

    flagged = []
    stats = {cat: 0 for cat in RISK_CATEGORIES}

    for i, item in enumerate(items):
        text = item.get("text", "")
        if not text:
            continue

        item_hits = {}
        for cat_id, cat_def in RISK_CATEGORIES.items():
            reasons = match_category(text, cat_def)
            if reasons:
                item_hits[cat_id] = reasons
                stats[cat_id] += 1

        if item_hits:
            risk_level = compute_risk_level(item_hits)
            flagged.append({
                "index": i,
                "id": item.get("id", ""),
                "type": item.get("type", ""),
                "text": text,
                "text_preview": text[:100],
                "risk_level": risk_level,
                "categories": {
                    cat_id: {
                        "label": RISK_CATEGORIES[cat_id]["label"],
                        "reasons": reasons,
                    }
                    for cat_id, reasons in item_hits.items()
                },
                "url": f"https://x.com/RealYDT/status/{item.get('id', '')}",
            })

        if (i + 1) % 2000 == 0:
            print(f"  Scanned {i + 1}/{len(items)}... ({len(flagged)} flagged so far)")

    # Sort by risk level (HIGH first)
    level_order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    flagged.sort(key=lambda x: level_order.get(x["risk_level"], 9))

    # Print summary
    print(f"\n{'='*60}")
    print(f"  Risk Audit Complete")
    print(f"  Total scanned: {len(items)}")
    print(f"  Total flagged: {len(flagged)}")
    print(f"{'='*60}")
    print(f"\nBy category:")
    for cat_id, count in stats.items():
        label = RISK_CATEGORIES[cat_id]["label"]
        level = RISK_CATEGORIES[cat_id]["level"]
        print(f"  [{level}] {label}: {count} hits")

    high_count = sum(1 for f in flagged if f["risk_level"] == "HIGH")
    med_count = sum(1 for f in flagged if f["risk_level"] == "MEDIUM")
    low_count = sum(1 for f in flagged if f["risk_level"] == "LOW")
    print(f"\nBy risk level:")
    print(f"  HIGH:   {high_count}")
    print(f"  MEDIUM: {med_count}")
    print(f"  LOW:    {low_count}")

    # Print HIGH risk items in detail
    if high_count > 0:
        print(f"\n{'='*60}")
        print(f"  HIGH RISK ITEMS (must review)")
        print(f"{'='*60}")
        for item in flagged:
            if item["risk_level"] == "HIGH":
                print(f"\n  [{item['risk_level']}] ID: {item['id']}")
                print(f"  URL: {item['url']}")
                print(f"  Text: {item['text_preview']}")
                for cat_id, cat_info in item["categories"].items():
                    print(f"  Category: {cat_info['label']}")
                    for r in cat_info["reasons"][:3]:
                        print(f"    - {r}")

    # Save full report
    report = {
        "scan_date": "2026-06-28",
        "total_scanned": len(items),
        "total_flagged": len(flagged),
        "summary": {
            "high": high_count,
            "medium": med_count,
            "low": low_count,
        },
        "category_stats": {
            cat_id: {
                "label": RISK_CATEGORIES[cat_id]["label"],
                "level": RISK_CATEGORIES[cat_id]["level"],
                "count": count,
            }
            for cat_id, count in stats.items()
        },
        "flagged_items": flagged,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    print(f"\nFull report saved: {output_path}")


if __name__ == "__main__":
    main()
