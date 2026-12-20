#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""知识库健康审计：结构之外的四个维度（覆盖 / 可执行 / 反例 / 时效）。

用法：
    python3 kb_audit.py <知识库根目录> [--out 报告.md] [--strict]

--strict 时，总分 <80 返回退出码 1（可用于更新流程的门禁）。
"""
import os, re, sys, glob, argparse
import yaml


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--out", default=None)
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()
    root = os.path.abspath(args.root)

    docs = sorted(glob.glob(os.path.join(root, "0[1-7]-*", "*.md")))
    idx = yaml.safe_load(read(os.path.join(root, "00-AGENT/INDEX.yaml")))
    routes = idx.get("routes", []) or []
    documents = idx.get("documents", []) or []

    # ---------- 覆盖 ----------
    routed = set()
    for r in routes:
        for ref in r.get("read", []) or []:
            routed.add(ref.split("#")[0].strip())
    orphans = [d["path"] for d in documents if d.get("path") not in routed]
    mods = sorted({os.path.basename(os.path.dirname(d)) for d in docs})
    mod_routed = {p.split("/")[0] for p in routed if "/" in p}
    mod_orphan = [m for m in mods if m not in mod_routed]

    # ---------- 可执行 ----------
    rules_txt = read(os.path.join(root, "00-AGENT/RULES.md"))
    rules, cur, basis = [], None, []
    for line in rules_txt.splitlines():
        m = re.match(r"^(R-\d+)｜(.+)$", line.strip())
        if m:
            if cur:
                rules.append((cur[0], cur[1], basis))
            cur, basis = (m.group(1), m.group(2)), []
        elif line.strip().startswith("依据：") and cur:
            basis.append(line.strip()[3:].strip())
    if cur:
        rules.append((cur[0], cur[1], basis))
    judgeable = [r for r in rules if "→" in r[1]]
    with_basis = [r for r in rules if r[2] and r[2][0] not in ("—", "-", "")]
    judge_rate = len(judgeable) / max(len(rules), 1)
    basis_rate = len(with_basis) / max(len(rules), 1)
    no_basis = [r[0] for r in rules if not r[2] or r[2][0] in ("—", "-", "")]

    # ---------- 反例 ----------
    ap_txt = read(os.path.join(root, "00-AGENT/ANTI-PATTERNS.md"))
    aps = re.findall(r"^### (AP-\d+)", ap_txt, re.M)
    density = len(aps) / max(len(docs), 1)
    has_top = "高频 TOP 10" in ap_txt or "TOP 10" in ap_txt

    # ---------- 质量下限 ----------
    low = []
    for p in docs:
        t = read(p)
        chars = len(re.findall(r"[\u4e00-\u9fa5]", t))
        tables = t.count("|---")
        h2 = len(re.findall(r"^## ", t, re.M))
        issues = []
        if chars < 1500:
            issues.append("字数%d" % chars)
        if tables < 2:
            issues.append("表%d" % tables)
        if h2 < 4:
            issues.append("小节%d" % h2)
        if issues:
            low.append((os.path.relpath(p, root), "、".join(issues)))

    # ---------- 时效风险 ----------
    risk = []
    for p in docs:
        t = read(p)
        for m in re.finditer(r"\d[\d,\.]*\s*(?:元/千字|元／千字|元每千字)", t):
            ctx = t[max(0, m.start() - 180): m.end() + 180]
            if not re.search(r"示例值|以当期公告为准|以平台当期公告为准|区间", ctx):
                risk.append((os.path.relpath(p, root), m.group(0)))

    # ---------- 评分 ----------
    s_cover = max(0, 25 - 3 * len(orphans) - 2 * len(mod_orphan))
    s_exec = round(judge_rate * 15 + basis_rate * 10)
    s_anti = (15 if density >= 1.5 else round(density / 1.5 * 15)) + (10 if has_top else 0)
    s_fresh = max(0, 25 - 2 * len(risk))
    total = s_cover + s_exec + s_anti + s_fresh

    verdict = "健康" if total >= 90 else "可用" if total >= 80 else "需返工"

    L = []
    L.append("# 知识库健康审计\n")
    L.append("根目录：`%s`｜正文 %d 篇｜路由 %d 条｜规则 %d 条｜反例 %d 组\n" % (root, len(docs), len(routes), len(rules), len(aps)))
    L.append("## 总分：%d / 100（%s）\n" % (total, verdict))
    L.append("| 维度 | 得分 | 依据 |")
    L.append("|---|---|---|")
    L.append("| 覆盖 | %d/25 | 孤儿文档 %d，孤儿模块 %d |" % (s_cover, len(orphans), len(mod_orphan)))
    L.append("| 可执行 | %d/25 | 可判定 %.0f%%，挂依据 %.0f%% |" % (s_exec, judge_rate * 100, basis_rate * 100))
    L.append("| 反例 | %d/25 | 密度 %.2f（目标 ≥1.5），TOP10 %s |" % (s_anti, density, "有" if has_top else "缺"))
    L.append("| 时效 | %d/25 | 未标口径的数字 %d 处 |" % (s_fresh, len(risk)))

    if orphans:
        L.append("\n## 孤儿文档（有索引、无路由）\n")
        L += ["- `%s`" % o for o in orphans]
    if mod_orphan:
        L.append("\n## 孤儿模块（没有任何路由指向）\n")
        L += ["- `%s`" % o for o in mod_orphan]
    if no_basis:
        L.append("\n## 规则缺依据锚点\n")
        L.append("- " + "、".join(no_basis))
    if low:
        L.append("\n## 未达质量下限的正文\n")
        L.append("| 文件 | 问题 |")
        L.append("|---|---|")
        for p, i in low:
            L.append("| `%s` | %s |" % (p, i))
    if risk:
        L.append("\n## 时效风险（数字未标口径）\n")
        L.append("| 文件 | 数字 |")
        L.append("|---|---|")
        for p, d in risk:
            L.append("| `%s` | %s |" % (p, d))

    L.append("\n## 下一步\n")
    if total >= 90:
        L.append("1. 保持：新增素材按 `UPDATE-PROTOCOL.md` 走，不要绕过去重。")
        L.append("2. 继续把「判据覆盖率」往 95% 推：把不可判定的规则降级为正文。")
    else:
        if orphans:
            L.append("1. 先给孤儿文档补路由（INDEX.yaml 的 routes），否则 Agent 永远取不到。")
        if not has_top:
            L.append("2. 反例库补一个「高频 TOP 10」小节。")
        if risk:
            L.append("3. 给未标口径的数字补「示例值 / 以当期公告为准」，或删掉数字。")
        if no_basis:
            L.append("4. 给缺依据的规则挂真实 `##` 锚点，挂不上就说明该条没有正文支撑。")

    report = "\n".join(L) + "\n"
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(report)
        print("已写入 %s｜总分 %d（%s）" % (args.out, total, verdict))
    else:
        print(report)

    if args.strict and total < 80:
        sys.exit(1)


if __name__ == "__main__":
    main()
