#!/usr/bin/env python3
import json
import re
from pathlib import Path

KEYWORDS_NSFW = [
    # Explicit actions / services
    "约炮", "卖淫", "妓女", "嫖娼", "援交", "招嫖", "外围女", "包养", "做爱", "打飞机", "射精", "内射",
    "群p", "乱交", "乱伦", "调教", "sm", "推油", "车震", "野战", "口交", "毒龙", "冰火",
    # Porn terms / Media
    "黄推", "色情", "黄片", "色图", "无码", "有码", "步兵", "骑兵", "番号", "车牌号", "求出处", 
    "磁力链", "迅雷下载", "门事件", "流出", "偷拍", "探花", "福利姬", "网黄", "成人视频", "三级片", "情色", "av女优",
    # Explicit physical descriptions
    "巨乳", "童颜", "萝莉", "黑丝", "白丝", "走光", "露点", "大尺度", "极品少妇", "熟女", "绿帽", "母狗", "骚货",
    "爆乳", "美腿", "尤物", "重口", "双飞", "人妻"
]

def scan():
    source_path = Path("d:/360MoveData/Users/Admin/Documents/RealYDT OS/.tmp_delete_non_ai.json")
    with open(source_path, encoding="utf-8") as f:
        data = json.load(f)
    items = data.get("items", data)
    
    # Load previously deleted IDs (from round 1 and round 2)
    deleted_ids = set()
    
    # Round 1
    try:
        with open("risk_targets.json", encoding="utf-8") as f:
            r1 = json.load(f).get("items", [])
            for t in r1: deleted_ids.add(t["id"])
    except FileNotFoundError:
        pass
        
    # Round 2
    try:
        with open("second_pass_targets.md", encoding="utf-8") as f:
            for line in f:
                # Extract ID from "### 1. ID: 123456"
                if line.startswith("###") and "ID:" in line:
                    parts = line.split("ID:")
                    if len(parts) > 1:
                        tid = parts[1].strip()
                        deleted_ids.add(tid)
    except FileNotFoundError:
        pass

    flagged = []
    
    for item in items:
        if item.get("id") in deleted_ids:
            continue
            
        text = item.get("text", "").lower()
        if not text:
            continue
            
        hit_words = []
        for kw in KEYWORDS_NSFW:
            if kw == "sm":
                # Only match 'sm' as a distinct word or isolated token
                if re.search(r"(?<![a-z])sm(?![a-z])", text):
                    hit_words.append("sm")
            else:
                if kw.lower() in text:
                    hit_words.append(kw)
                
        # Regex for '骚' to avoid normal usage like "风骚"
        if re.search(r"(?<!风)骚(?!客|气|动|乱)", text):
            # standalone 骚
            hit_words.append("骚(独立字)")
            
        if hit_words:
            flagged.append({
                "id": item.get("id"),
                "text": text[:150].replace("\n", " "),
                "hits": hit_words
            })
            
    with open("nsfw_targets.md", "w", encoding="utf-8") as out:
        out.write(f"# 成人/软色情内容专项排查 (共 {len(flagged)} 条)\n\n")
        out.write("已排除之前删除的所有推文。\n\n")
        for i, item in enumerate(flagged, 1):
            out.write(f"### {i}. ID: {item['id']}\n")
            out.write(f"- **匹配词**: {', '.join(item['hits'])}\n")
            out.write(f"- **预览**: {item['text']}\n")
            out.write(f"- **链接**: https://x.com/RealYDT/status/{item['id']}\n\n")
            
    print(f"Done. Found {len(flagged)} items.")

if __name__ == '__main__':
    scan()
