#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从自己的稿件结果里找规律（只统计、出候选结论，不改知识库）。

用法：
    python3 learn_from_results.py data/results.csv --out 00-AGENT/LEARNING-REPORT.md

CSV 列：
    date,title,platform,genre,words,card_at,reversals,passed,completion,unlocks,notes
    passed: yes/no；completion/unlocks 可空（0–1 的小数）

原则：
- 样本 <20 只描述，不下结论。
- 任何差异都要同时给样本量与「需要多少样本才敢改库」。
"""
import csv, os, argparse
from collections import defaultdict


def rate(rows):
    n = len(rows)
    if not n:
        return 0, 0
    p = sum(1 for r in rows if str(r.get("passed", "")).strip().lower() in ("yes", "y", "1", "true"))
    return p, n


def pct(p, n):
    return "—" if not n else "%.0f%%（%d/%d）" % (p * 100.0 / n, p, n)


def bucket_words(w):
    try:
        w = int(float(w))
    except Exception:
        return "未知"
    if w < 10000:
        return "<1万"
    if w <= 20000:
        return "1–2万"
    return ">2万"


def bucket_card(c):
    try:
        c = int(float(c))
    except Exception:
        return "未知"
    if c < 3000:
        return "<3000"
    if c <= 4500:
        return "3000–4500"
    return ">4500"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    if not os.path.exists(args.csv):
        print("找不到 %s。先按 data/results.csv 的表头建一个。" % args.csv)
        return

    with open(args.csv, encoding="utf-8-sig") as f:
        rows = [r for r in csv.DictReader(f) if r.get("title")]
    n = len(rows)

    L = []
    L.append("# 学习报告（结果反馈）\n")
    L.append("样本：%d 篇｜生成时间：自动\n" % n)
    if n < 20:
        L.append("> 样本不足 20 篇，以下只做描述，**不构成调库依据**。先把表填满。\n")

    L.append("## 一、总体\n")
    p, t = rate(rows)
    L.append("| 指标 | 值 |")
    L.append("|---|---|")
    L.append("| 过稿率 | %s |" % pct(p, t))
    comp = [float(r["completion"]) for r in rows if str(r.get("completion", "")).strip().replace(".", "", 1).isdigit()]
    if comp:
        L.append("| 平均完读 | %.2f |" % (sum(comp) / len(comp)))
    L.append("")

    dims = [
        ("平台", lambda r: r.get("platform", "") or "未知"),
        ("题材", lambda r: r.get("genre", "") or "未知"),
        ("字数档", lambda r: bucket_words(r.get("words"))),
        ("卡点位置", lambda r: bucket_card(r.get("card_at"))),
        ("反转层数", lambda r: str(r.get("reversals", "") or "未知")),
    ]

    L.append("## 二、分组对比\n")
    for name, fn in dims:
        g = defaultdict(list)
        for r in rows:
            g[fn(r)].append(r)
        L.append("### %s\n" % name)
        L.append("| 分组 | 过稿率 | 样本 |")
        L.append("|---|---|---|")
        for k in sorted(g, key=lambda x: -len(g[x])):
            pp, tt = rate(g[k])
            L.append("| %s | %s | %d |" % (k, pct(pp, tt), tt))
        L.append("")

    L.append("## 三、候选结论（需人确认）\n")
    cands = []

    def contrast(fn, label_true, label_false, key_desc):
        a = [r for r in rows if fn(r) == label_true]
        b = [r for r in rows if fn(r) == label_false]
        pa, na = rate(a)
        pb, nb = rate(b)
        if na >= 5 and nb >= 5 and na + nb >= 12:
            diff = (pa / na - pb / nb) * 100
            if abs(diff) >= 15:
                better = label_true if diff > 0 else label_false
                cands.append((key_desc, "%s 过稿率 %s，%s 为 %s" % (label_true, pct(pa, na), label_false, pct(pb, nb)),
                              better, abs(diff)))

    contrast(lambda r: bucket_card(r.get("card_at")) == "3000–4500", "3000–4500", "<3000", "卡点位置")
    contrast(lambda r: str(r.get("reversals")).strip() in ("2", "2.0"), "双层反转", "单层反转", "反转层数")
    contrast(lambda r: bucket_words(r.get("words")) == "1–2万", "1–2万", "<1万", "字数档")

    if not cands:
        L.append("暂无可报告的结构性差异（样本不足或差异 <15 个百分点）。继续填表。\n")
    else:
        for i, (k, ev, better, diff) in enumerate(cands, 1):
            need = 30 if diff < 25 else 20
            L.append("%d. **%s**：%s，差异 %d 个百分点。看起来「%s」更优。" % (i, k, ev, round(diff), better))
            L.append("   - 可能的其他解释：题材、平台、编辑偏好未控制。")
            L.append("   - 敢改库的门槛：累计 %d 篇且连续两周同向。改之前先看 `UPDATE-PROTOCOL.md` 第五节。" % need)
            L.append("")

    L.append("## 四、该动哪里（若确认）\n")
    L.append("| 结论 | 动哪 | 怎么动 |")
    L.append("|---|---|---|")
    L.append("| 卡点位置有差异 | `AGENT.md` 默认值表 + `02-02` | 只改 `main_card_at` 默认值，不改五原则 |")
    L.append("| 双层反转更稳 | `AGENT.md` 默认值 + `RUBRIC` Q12 | 把 `reversal_layers` 默认改 2；Q12 的 1 分描述收紧 |")
    L.append("| 字数档有差异 | `AGENT.md` 默认值 | 改 `length_target`，并在假设栏声明 |")
    L.append("")

    report = "\n".join(L) + "\n"
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(report)
        print("已写入 %s｜样本 %d" % (args.out, n))
    else:
        print(report)


if __name__ == "__main__":
    main()
