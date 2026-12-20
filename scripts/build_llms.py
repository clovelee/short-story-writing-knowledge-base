#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 llms.txt —— 给任意 LLM 的入口摘要（llms.txt 标准格式）。

用法：
    python3 build_llms.py <知识库目录>

产出：<知识库目录>/llms.txt

结构：
    # 库名
    > 一句话摘要
    说明段
    ## 先读 / 自检 / 各模块 / 维护 / Optional
    - [标题](相对路径): 一句描述

只读 Markdown，不改任何正文。
"""
import os, re, sys, glob

SKIP = re.compile(r"(QUEUE|CHANGELOG|OPEN-QUESTIONS|REPORT|AUDIT|SCAN|INBOX|开始这里)", re.I)


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def title_of(p):
    m = re.search(r"^# (.+)$", read(p), re.M)
    return m.group(1).strip() if m else os.path.basename(p)[:-3]


def desc_of(p, n=45):
    lines = read(p).splitlines()
    started = False
    buf = []
    for ln in lines:
        s = ln.strip()
        if not started:
            if s.startswith("#") or not s:
                continue
            started = True
        if not s:
            break
        buf.append(s)
    d = re.sub(r"[*`>]", "", " ".join(buf)).strip()
    return (d[:n] + "…") if len(d) > n else d


def link(root, p, desc):
    rel = os.path.relpath(p, root).replace(os.sep, "/")
    return "- [%s](%s): %s" % (title_of(p), rel, desc)


def main():
    root = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
    name = os.path.basename(root.rstrip("/"))

    # 摘要：README 首段，否则 AGENT.md 首段
    summary = ""
    for cand in ("README.md", "AGENT.md"):
        p = os.path.join(root, cand)
        if os.path.exists(p):
            summary = desc_of(p, 200)
            break

    docs = sorted(glob.glob(os.path.join(root, "0[1-9]-*", "*.md")))
    rules = os.path.join(root, "00-AGENT/RULES.md")
    aps = os.path.join(root, "00-AGENT/ANTI-PATTERNS.md")
    n_rules = len(re.findall(r"^R-\d+｜", read(rules), re.M)) if os.path.exists(rules) else 0
    n_ap = len(re.findall(r"^###\s*AP-\d+", read(aps), re.M)) if os.path.exists(aps) else 0

    L = []
    L.append("# %s\n" % name)
    L.append("> %s\n" % summary)
    L.append("本文件是给 LLM / Agent 的入口摘要。库里的每一条都写成「条件 → 动作」，可执行、可打分、可返工。")
    L.append("先读 `AGENT.md`；具体任务按 `00-AGENT/INDEX.yaml` 路由到 1–3 个小节，不要整库加载。")
    L.append("规模：%d 篇方法 / %d 条规则 / %d 组反例。\n" % (len(docs), n_rules, n_ap))

    def section(h2, items):
        if not items:
            return
        L.append("## %s\n" % h2)
        L.extend(items)
        L.append("")

    core = []
    for fn, note in [
        ("AGENT.md", "入口协议：加载顺序、模式判定、状态机、默认值、交付契约"),
        ("00-AGENT/RULES.md", "硬规则：条件 → 动作，E 组合规不可协商"),
        ("00-AGENT/INDEX.yaml", "路由表：任务信号 → 精确小节，每轮取 1–3 节"),
    ]:
        p = os.path.join(root, fn)
        if os.path.exists(p):
            core.append(link(root, p, note))
    section("先读", core)

    check = []
    for fn, note in [
        ("00-AGENT/RUBRIC.md", "自检评分：分档可指认、有阈值、有一票否决"),
        ("00-AGENT/ANTI-PATTERNS.md", "反例库：✗/✓ 对照 + 判据 + 改法，末尾 TOP10"),
        ("00-AGENT/story_state.schema.yaml", "多轮创作的状态文件模板"),
    ]:
        p = os.path.join(root, fn)
        if os.path.isfile(p):
            if fn.endswith((".yaml", ".yml")):
                rel = os.path.relpath(p, root).replace(os.sep, "/")
                check.append("- [%s](%s): %s" % (os.path.basename(p), rel, note))
            else:
                check.append(link(root, p, note))
    section("自检与返工", check)

    for d in sorted(glob.glob(os.path.join(root, "0[1-9]-*"))):
        files = [f for f in sorted(os.listdir(d)) if f.endswith(".md") and not f.startswith("_")]
        if not files:
            continue
        items = [link(root, os.path.join(d, f), desc_of(os.path.join(d, f))) for f in files]
        section(os.path.basename(d), items)

    maint = []
    for fn, note in [
        ("00-AGENT/UPDATE-PROTOCOL.md", "增量入库：七步、准入四条、冲突裁决"),
        ("00-AGENT/LEARNING-LOOP.md", "学习回路：外部信号 / 结果反馈 / 规则命中"),
        ("开始这里.md", "人读的上手说明（Agent 可跳过）"),
    ]:
        p = os.path.join(root, fn)
        if os.path.exists(p):
            maint.append(link(root, p, note))
    section("维护", maint)

    opt = []
    if os.path.exists(os.path.join(root, "README.md")):
        opt.append(link(root, os.path.join(root, "README.md"), "给人看的门面：定位、边界、怎么扩"))
    if os.path.exists(os.path.join(root, "index.html")):
        opt.append("- [index.html](index.html): 浏览器阅读版（单文件、离线、可搜索）")
    if os.path.exists(os.path.join(root, "00-AGENT/CHANGELOG.md")):
        opt.append("- [CHANGELOG.md](00-AGENT/CHANGELOG.md): 变更日志")
    section("Optional", opt)

    out = os.path.join(root, "llms.txt")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(L).rstrip() + "\n")

    # 兼容只认 llm.txt 的工具：放一个 4 行指针，不复制内容，避免不同步
    alias = os.path.join(root, "llm.txt")
    with open(alias, "w", encoding="utf-8") as f:
        f.write("# %s\n\n本库的 LLM 入口文件是 **llms.txt**（llms.txt 标准格式）。\n请直接读取同目录下的 `llms.txt`。\n" % name)
    print("llms.txt: %d 条链接 | %s（另附 llm.txt 指针）" % (sum(1 for x in L if x.startswith("- [")), out))


if __name__ == "__main__":
    main()
