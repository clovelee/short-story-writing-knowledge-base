#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""扫描本地短故事资料，生成入库候选清单（只读，不改知识库）。

用法：
    python3 scan_materials.py <资料目录> [--out 输出.md] [--limit 60]

支持 .md / .txt；装了 python-docx 可读 .docx，装了 pypdf 可读 .pdf，
否则在清单里标记「需先转文本」，不猜内容。
"""
import os, re, sys, argparse

MODULE_HINTS = [
    ("01-开篇与钩子", ["开篇", "开头", "前300", "钩子", "标题", "选题", "导语", "简介", "点击"]),
    ("02-结构与节奏", ["结构", "节奏", "大纲", "卡点", "付费", "反转", "伏笔", "中段", "结局", "章节"]),
    ("03-人物与关系", ["人物", "主角", "反派", "人设", "关系", "配角", "张力", "感情线"]),
    ("04-语言与沉浸", ["对话", "细节", "文笔", "语感", "文风", "ai味", "描写", "第一人称", "视角"]),
    ("05-题材赛道库", ["现实", "世情", "甜", "虐", "古言", "宫斗", "宅斗", "脑洞", "悬疑", "玄幻", "同人"]),
    ("06-平台与投稿", ["番茄", "盐选", "知乎", "七猫", "签约", "稿费", "分成", "投稿", "保底", "征稿"]),
    ("07-改稿与自检", ["拒稿", "改稿", "修改", "卡文", "扩写", "缩写", "复盘", "数据"]),
]

TYPE_HINTS = {
    "B 反例": ["反例", "坏句", "✗", "对照", "改写", "ai味", "一眼假", "病句"],
    "C 事实": ["签约", "稿费", "分成", "保底", "门槛", "征稿", "公告", "审核", "平台规则"],
    "D 案例": ["拒稿", "过稿", "复盘", "数据", "编辑说", "我的稿", "被拒"],
    "A 技法": ["结构", "节奏", "开篇", "钩子", "反转", "卡点", "人物", "对话", "伏笔", "张力", "方法"],
}

TYPE_TO_TARGET = {
    "A 技法": "对应模块正文 + RULES 一条",
    "B 反例": "00-AGENT/ANTI-PATTERNS.md",
    "C 事实": "06-平台与投稿/ 对应篇（须标日期口径）",
    "D 案例": "07-改稿与自检/ + 校准 RUBRIC",
    "E 观点": "只进正文，不进规则",
}


def read_text(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".md", ".txt"):
        with open(path, encoding="utf-8", errors="ignore") as f:
            return f.read()
    if ext == ".docx":
        try:
            import docx
            return "\n".join(p.text for p in docx.Document(path).paragraphs)
        except Exception:
            return None
    if ext == ".pdf":
        try:
            from pypdf import PdfReader
            return "\n".join((pg.extract_text() or "") for pg in PdfReader(path).pages)
        except Exception:
            return None
    return None


def classify(text):
    low = text.lower()
    scores = {}
    for t, kws in TYPE_HINTS.items():
        scores[t] = sum(low.count(k.lower()) for k in kws)
    best = max(scores, key=scores.get)
    if scores[best] == 0:
        return "E 观点"
    return best


def suggest_module(text, title=""):
    low = text.lower()
    head = title.lower()
    best, score = None, 0
    for mod, kws in MODULE_HINTS:
        s = sum(low.count(k.lower()) for k in kws)
        s += sum(head.count(k.lower()) for k in kws) * 6   # 标题命中权重更高
        if s > score:
            best, score = mod, s
    return best or "待定"


def keywords(text, n=6):
    words = re.findall(r"[\u4e00-\u9fa5]{2,6}", text)
    stop = set("我们 你们 他们 自己 一个 这个 那个 什么 因为 所以 但是 如果 就是 可以 没有 已经 时候 这样 那样 不是 还是 只是 其实".split())
    freq = {}
    for w in words:
        if w in stop:
            continue
        freq[w] = freq.get(w, 0) + 1
    return "、".join([w for w, _ in sorted(freq.items(), key=lambda x: -x[1])[:n]])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--out", default=None)
    ap.add_argument("--limit", type=int, default=60)
    args = ap.parse_args()

    files = []
    for root, _, names in os.walk(args.src):
        for fn in sorted(names):
            if fn.startswith(".") or fn.startswith("~$"):
                continue
            if os.path.splitext(fn)[1].lower() in (".md", ".txt", ".docx", ".pdf"):
                files.append(os.path.join(root, fn))
    files = files[: args.limit]

    rows = []
    for i, p in enumerate(files, 1):
        text = read_text(p)
        rel = os.path.relpath(p, args.src)
        if text is None:
            rows.append((i, rel, "—", "需先转文本", "—", "—", "—"))
            continue
        chars = len(re.findall(r"[\u4e00-\u9fa5]", text))
        first = next((l.strip(" #\t") for l in text.splitlines() if l.strip()), "")[:40]
        t = classify(text)
        rows.append((i, rel, str(chars), first, t, suggest_module(text, rel + " " + first), keywords(text)))

    out = []
    out.append("# 素材扫描结果\n")
    out.append("文件：%s｜共 %d 份（上限 %d）\n" % (args.src, len(rows), args.limit))
    out.append("| # | 文件 | 汉字 | 首行 | 疑似类型 | 建议模块 | Top 关键词 |")
    out.append("|---|---|---|---|---|---|---|")
    for r in rows:
        out.append("| %s | %s | %s | %s | %s | %s | %s |" % tuple(str(x).replace("|", "/") for x in r))

    out.append("\n## 类型 → 落点\n")
    out.append("| 类型 | 去处 |")
    out.append("|---|---|")
    for k, v in TYPE_TO_TARGET.items():
        out.append("| %s | %s |" % (k, v))
    out.append("\n> 下一步：按 `00-AGENT/UPDATE-PROTOCOL.md` 的 S2–S4，逐份定性、去重、写落点表；落点表确认前不改正文。\n")

    report = "\n".join(out)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(report)
        print("已写入 %s（%d 份）" % (args.out, len(rows)))
    else:
        print(report)


if __name__ == "__main__":
    main()
