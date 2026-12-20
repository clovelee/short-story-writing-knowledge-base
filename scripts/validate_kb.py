#!/usr/bin/env python3
"""交付前校验 Agent 知识库。零依赖（yaml 可选）。

用法：
    python3 validate_kb.py <知识库根目录>

检查项：
  1. 每篇正文 H1 唯一且非空
  2. INDEX.yaml 中的所有 "path#小节" 锚点真实存在
  3. RULES.md 的「依据：」路径与小节有效
  4. AP-nn 引用闭合（引用了但反例库里没有 → 报错）
  5. 临时文件残留（_ 开头 / .tmp）
  6. 六件套是否齐全

退出码：0 全通过；1 有问题。
"""
import os
import re
import sys

REQUIRED = [
    "AGENT.md",
    "00-AGENT/RULES.md",
    "00-AGENT/RUBRIC.md",
    "00-AGENT/ANTI-PATTERNS.md",
    "00-AGENT/INDEX.yaml",
]

errors, warns = [], []


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def md_files(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for fn in filenames:
            if fn.endswith(".md"):
                yield os.path.join(dirpath, fn)


def check_headings(root):
    for p in md_files(root):
        txt = read(p)
        h1 = re.findall(r"^# .+", txt, re.M)
        rel = os.path.relpath(p, root)
        if rel in ("README.md",):
            continue
        if len(h1) == 0:
            errors.append("缺少 H1：%s" % rel)
        elif len(h1) > 1:
            errors.append("H1 不唯一（%d 个）：%s" % (len(h1), rel))
        if len(txt.strip()) < 200:
            warns.append("内容过短（<200 字）：%s" % rel)


def check_anchor(root, ref, source):
    if "#" not in ref:
        return
    path, sec = ref.split("#", 1)
    if "<" in ref or "{{" in ref:
        warns.append("%s → 占位符未填：%s" % (source, ref))
        return
    full = os.path.join(root, path)
    if not os.path.exists(full):
        errors.append("%s → 文件不存在：%s" % (source, path))
        return
    txt = read(full)
    sec = sec.strip()
    if ("## " + sec) not in txt and ("## " + sec.replace(" ", "")) not in txt.replace(" ", ""):
        errors.append("%s → 小节不存在：%s" % (source, ref))


def check_index(root):
    p = os.path.join(root, "00-AGENT/INDEX.yaml")
    if not os.path.exists(p):
        errors.append("缺少 00-AGENT/INDEX.yaml")
        return
    txt = read(p)
    # YAML 里含转义引号的标题（如 \"演\"）会截断朴素正则，先替换再还原
    sentinel = "\x01"
    safe = txt.replace('\\"', sentinel)
    refs = re.findall(r'"([^"\n]+\.md)#([^"\n]+)"', safe)
    refs = [(a, b.replace(sentinel, '"')) for a, b in refs]
    if not refs:
        warns.append("INDEX.yaml 里没有找到 path#section 形式的锚点")
    for path, sec in refs:
        check_anchor(root, "%s#%s" % (path, sec), "INDEX.yaml")
    n_routes = len(re.findall(r"^  - id:\s*ROUTE", txt, re.M))
    if n_routes < 10:
        warns.append("routes 只有 %d 条，建议 ≥10" % n_routes)
    if "avoid:" not in txt:
        warns.append("INDEX.yaml 缺少 avoid（反向路由）")


def check_rules(root):
    p = os.path.join(root, "00-AGENT/RULES.md")
    if not os.path.exists(p):
        errors.append("缺少 00-AGENT/RULES.md")
        return
    txt = read(p)
    rules = re.findall(r"^R-\d+", txt, re.M)
    if len(rules) < 30:
        warns.append("RULES 只有 %d 条，建议 ≥50" % len(rules))
    n = 0
    for line in txt.splitlines():
        s = line.strip()
        if not s.startswith("依据："):
            continue
        ref = s[len("依据："):].strip()
        if ref in ("—", "-", ""):
            continue
        n += 1
        check_anchor(root, ref, "RULES.md")
    if n == 0:
        warns.append("RULES 的条目没有挂依据锚点")


def check_ap(root):
    ap_file = os.path.join(root, "00-AGENT/ANTI-PATTERNS.md")
    if not os.path.exists(ap_file):
        errors.append("缺少 00-AGENT/ANTI-PATTERNS.md")
        return
    ap = read(ap_file)
    defined = set(re.findall(r"^###\s*(AP-\d+)", ap, re.M))
    if len(defined) < 30:
        warns.append("ANTI-PATTERNS 只有 %d 组，建议 ≥60" % len(defined))
    used = set()
    for name in ("RULES.md", "RUBRIC.md", "../AGENT.md"):
        f = os.path.join(root, "00-AGENT", name)
        if os.path.exists(f):
            used |= set(re.findall(r"AP-\d+", read(f)))
    for u in sorted(used - defined):
        errors.append("引用了不存在的反例编号：%s" % u)


def check_rubric(root):
    p = os.path.join(root, "00-AGENT/RUBRIC.md")
    if not os.path.exists(p):
        errors.append("缺少 00-AGENT/RUBRIC.md")
        return
    txt = read(p)
    items = re.findall(r"^\|\s*(\d+)\s*\|", txt, re.M)
    if len(items) < 12:
        warns.append("RUBRIC 评分项只有 %d 项，建议 15-25 项" % len(items))


def check_temp(root):
    for dirpath, dirnames, filenames in os.walk(root):
        for fn in filenames:
            if fn.startswith("_") or fn.endswith(".tmp") or fn.startswith("."):
                warns.append("临时文件残留：%s" % os.path.relpath(os.path.join(dirpath, fn), root))


def main():
    if len(sys.argv) < 2:
        print("用法：python3 validate_kb.py <知识库根目录>")
        sys.exit(1)
    root = os.path.abspath(sys.argv[1])
    if not os.path.isdir(root):
        print("目录不存在：%s" % root)
        sys.exit(1)

    for f in REQUIRED:
        if not os.path.exists(os.path.join(root, f)):
            errors.append("缺少必需文件：%s" % f)

    check_headings(root)
    check_index(root)
    check_rules(root)
    check_ap(root)
    check_rubric(root)
    check_temp(root)

    print("=" * 56)
    print("知识库校验：%s" % root)
    print("=" * 56)
    if errors:
        print("\n[FAIL] %d 个错误：" % len(errors))
        for e in errors:
            print("  ✗ " + e)
    if warns:
        print("\n[WARN] %d 个提示：" % len(warns))
        for w in warns:
            print("  · " + w)
    if not errors and not warns:
        print("\n全部通过。可以打包。")
    elif not errors:
        print("\n无阻断性错误。提示项建议逐条处理后打包。")
    print("")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
