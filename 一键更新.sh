#!/usr/bin/env bash
# 每周一次：抓信号 → 扫描 → 统计结果 → 校验 → 审计 → 重新生成网页
# 用法：./一键更新.sh
set -u
cd "$(dirname "$0")" || exit 1

echo "== 1/7 抓取信号源 =="
python3 scripts/collect_signals.py --sources sources.yaml --out inbox || echo "（抓取失败，跳过）"

echo "== 2/7 扫描 inbox =="
python3 scripts/scan_materials.py inbox --out 00-AGENT/INBOX-SCAN.md

echo "== 3/7 统计稿件结果 =="
python3 scripts/learn_from_results.py data/results.csv --out 00-AGENT/LEARNING-REPORT.md

echo "== 4/7 结构校验 =="
python3 scripts/validate_kb.py . || echo "（校验未通过，见上）"

echo "== 5/7 健康审计 =="
python3 scripts/kb_audit.py . --out 00-AGENT/AUDIT-latest.md || echo "（审计未通过，见上）"

echo "== 6/7 重新生成阅读版 =="
python3 scripts/build_site.py . || echo "（生成失败，跳过）"

echo "== 7/7 重新生成 llms.txt =="
python3 scripts/build_llms.py . || echo "（生成失败，跳过）"

echo
echo "看三份报告，再决定这周学哪 1–3 条："
echo "  00-AGENT/INBOX-SCAN.md"
echo "  00-AGENT/LEARNING-REPORT.md"
echo "  00-AGENT/AUDIT-latest.md"
