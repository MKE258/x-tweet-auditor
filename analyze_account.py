#!/usr/bin/env python3
import json
import re
from datetime import datetime
from collections import Counter
from pathlib import Path

def get_snowflake_time(tweet_id):
    try:
        tid = int(tweet_id)
        # Twitter snowflake epoch is 1288834974657
        timestamp_ms = (tid >> 22) + 1288834974657
        return datetime.fromtimestamp(timestamp_ms / 1000.0)
    except:
        return None

def analyze():
    print("Loading data...")
    source_path = Path("d:/360MoveData/Users/Admin/Documents/RealYDT OS/.tmp_delete_non_ai.json")
    with open(source_path, encoding="utf-8") as f:
        data = json.load(f)
    items = data.get("items", data)
    
    # Load all deleted IDs (80 + 193 + 73 = 346)
    deleted_ids = set()
    for file_name in ["risk_targets.json", "second_pass_targets.md", "nsfw_targets.md"]:
        path = Path(file_name)
        if path.exists():
            if path.suffix == ".json":
                with open(path, encoding="utf-8") as f:
                    for t in json.load(f).get("items", []):
                        deleted_ids.add(str(t["id"]))
            elif path.suffix == ".md":
                with open(path, encoding="utf-8") as f:
                    for line in f:
                        if line.startswith("###") and "ID:" in line:
                            parts = line.split("ID:")
                            if len(parts) > 1:
                                deleted_ids.add(parts[1].strip())
    
    # Filter items
    clean_items = [item for item in items if str(item.get("id")) not in deleted_ids]
    
    print(f"Total original: {len(items)}, Cleaned: {len(clean_items)}")
    
    # --- Analysis Metrics ---
    
    # 1. Type distribution
    type_counts = Counter()
    topic_counts = Counter()
    
    # 2. Timeline (Year-Month)
    timeline_counts = Counter()
    
    # 3. AI Keywords
    ai_keywords = [
        "ai", "agent", "chatgpt", "midjourney", "prompt", "大模型", "工作流", 
        "自动化", "gpt", "claude", "机器人", "提示词", "副业", "变现", "效率",
        "web3", "nft", "crypto", "区块链"
    ]
    keyword_hits = Counter()
    
    # 4. Content length
    total_len = 0
    
    for item in clean_items:
        text = item.get("text", "")
        if not text:
            continue
            
        t_type = item.get("type", "未知")
        type_counts[t_type] += 1
        
        topic = item.get("topic", "未分类")
        topic_counts[topic] += 1
        
        dt = get_snowflake_time(item.get("id"))
        if dt:
            ym = dt.strftime("%Y-%m")
            timeline_counts[ym] += 1
            
        text_lower = text.lower()
        for kw in ai_keywords:
            if kw in text_lower:
                keyword_hits[kw] += 1
                
        total_len += len(text)
        
    avg_len = total_len / len(clean_items) if clean_items else 0
    
    # Generate Report
    report = f"# @RealYDT 账号深度分析报告\n\n"
    report += f"> 基于清理后的 {len(clean_items)} 条纯净历史推文数据生成，为您呈现账号的演变与核心定位。\n\n"
    
    report += f"## 1. 账号基本盘\n"
    report += f"- **总推文量**: {len(clean_items)} 条\n"
    report += f"- **已清理风险/无关推文**: {len(items) - len(clean_items)} 条\n"
    report += f"- **平均推文字数**: {int(avg_len)} 字\n\n"
    
    report += f"## 2. 互动偏好 (内容类型)\n"
    report += "| 类型 | 数量 | 占比 |\n"
    report += "|---|---|---|\n"
    for t_type, count in type_counts.most_common():
        pct = (count / len(clean_items)) * 100
        report += f"| {t_type} | {count} | {pct:.1f}% |\n"
    report += "\n> **分析**: 可以看出账号是偏重于原创内容输出，还是以评论互动、高频转发为主。\n\n"
    
    report += f"## 3. 内容主题分布\n"
    for topic, count in topic_counts.most_common(10):
        report += f"- **{topic}**: {count} 条\n"
    report += "\n"
    
    report += f"## 4. 核心关键词图谱 (AI & Web3)\n"
    report += "| 关键词 | 提及次数 |\n"
    report += "|---|---|\n"
    for kw, count in keyword_hits.most_common():
        report += f"| {kw} | {count} |\n"
    report += "\n> **定位建议**: 从高频词可以看出，您的账号核心标签主要集中在哪些技术领域。\n\n"
    
    report += f"## 5. 账号活跃度时间线\n"
    report += "根据推文 ID 逆向解析的时间戳，您的活跃高峰期如下 (Top 10 月份):\n\n"
    for ym, count in timeline_counts.most_common(10):
        report += f"- **{ym}**: 发推 {count} 次\n"
    
    report += "\n## 6. 综合诊断结论\n"
    report += "1. **内容纯粹度**：经过多轮“焦土式”清洗，历史包袱已彻底卸下，目前保留的内容高度契合极客/AI工作者/Web3探索者的人设。\n"
    report += "2. **未来发展建议**：如果原创（原创）比例低于回复，建议后续增加系统性教程和长文(Threads)的比重，进一步强化“AI 工作流专家”的行业权威感。\n"
    
    with open("account_analysis_report.md", "w", encoding="utf-8") as f:
        f.write(report)
        
    print("Report generated: account_analysis_report.md")

if __name__ == "__main__":
    analyze()
