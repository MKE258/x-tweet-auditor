#!/usr/bin/env python3
import json
import re
import sys
from pathlib import Path

# Expanded keywords for maximum coverage
KEYWORDS_POLITICAL = [
    "习近平", "包子", "维尼", "习核心", "共产党", "中共", "CCP",
    "六四", "天安门", "8964", "法轮功", "藏独", "疆独", "港独", "台独",
    "五毛", "粉红", "粉蛆", "支那", "洼地", "墙国", "反贼", "公知",
    "赵家人", "献忠", "润出去", "走线", "抵制日货", "辱华", "反华"
]

KEYWORDS_NSFW = [
    "黄推", "约炮", "色情", "乱伦", "卖淫", "妓女"
]

KEYWORDS_INSULTS = [
    "傻逼", "脑残", "智障", "弱智", "废物", "人渣", "畜生", "贱种", "杂种",
    "死妈", "你妈", "妈的", "他妈", "狗娘养", "死全家", "去死", "滚蛋", "狗屁",
    "混蛋", "装逼", "傻吊", "牛马", "狗屎", "垃圾", "神经病", "绿茶"
]

KEYWORDS_SPAM = [
    "代刷", "发卡", "日赚",
    "机场推荐", "VPN推荐", "科学上网", "梯子推荐", "免翻", "翻墙教程",
    "破解版", "盗版资源"
]

def scan():
    source_path = Path("d:/360MoveData/Users/Admin/Documents/RealYDT OS/.tmp_delete_non_ai.json")
    with open(source_path, encoding="utf-8") as f:
        data = json.load(f)
    items = data.get("items", data)
    
    # Load previously deleted IDs so we don't flag them again
    try:
        with open("risk_targets.json", encoding="utf-8") as f:
            old_targets = json.load(f).get("items", [])
            deleted_ids = {t["id"] for t in old_targets}
    except FileNotFoundError:
        deleted_ids = set()

    flagged = []
    
    all_keywords = KEYWORDS_POLITICAL + KEYWORDS_NSFW + KEYWORDS_INSULTS + KEYWORDS_SPAM
    
    # False positives to ignore
    excludes = ["垃圾信息", "垃圾邮件", "垃圾桶", "他妈的究竟", "我妈的", "你妈的"]
    
    for item in items:
        if item.get("id") in deleted_ids:
            continue
            
        text = item.get("text", "").lower()
        if not text:
            continue
            
        if any(exc.lower() in text for exc in excludes):
            continue
            
        hit_words = []
        for kw in all_keywords:
            if kw.lower() in text:
                hit_words.append(kw)
                
        # Handle standalone "操" / "裸" / "嫖" / "骚" safely with regex
        if re.search(r"(?<!实|操|作|心|盘|体)操(?!作|心|盘|场)", text):
            hit_words.append("操(独立字)")
        if re.search(r"白嫖|嫖娼", text):
            hit_words.append("嫖")
            
        if hit_words:
            flagged.append({
                "id": item.get("id"),
                "text": text[:150].replace("\n", " "),
                "hits": hit_words
            })
            
    with open("second_pass_targets.md", "w", encoding="utf-8") as out:
        out.write(f"# 第二轮深度排查发现的推文 (共 {len(flagged)} 条)\n\n")
        out.write("已排除之前第一轮删除的 80 条，并优化了“操作”、“操心”等误杀词汇。\n\n")
        for i, item in enumerate(flagged, 1):
            out.write(f"### {i}. ID: {item['id']}\n")
            out.write(f"- **匹配词**: {', '.join(item['hits'])}\n")
            out.write(f"- **预览**: {item['text']}\n")
            out.write(f"- **链接**: https://x.com/RealYDT/status/{item['id']}\n\n")
            
    print(f"Done. Found {len(flagged)} items.")

if __name__ == '__main__':
    scan()
