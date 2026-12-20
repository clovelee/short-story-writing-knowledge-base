@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo == 1/7 抓取信号源 ==
python scripts\collect_signals.py --sources sources.yaml --out inbox

echo == 2/7 扫描 inbox ==
python scripts\scan_materials.py inbox --out 00-AGENT\INBOX-SCAN.md

echo == 3/7 统计稿件结果 ==
python scripts\learn_from_results.py data\results.csv --out 00-AGENT\LEARNING-REPORT.md

echo == 4/7 结构校验 ==
python scripts\validate_kb.py .

echo == 5/7 健康审计 ==
python scripts\kb_audit.py . --out 00-AGENT\AUDIT-latest.md

echo == 6/7 重新生成阅读版 ==
python scripts\build_site.py .

echo == 7/7 重新生成 llms.txt ==
python scripts\build_llms.py .

echo.
echo 看三份报告，再决定这周学哪 1-3 条：
echo   00-AGENT\INBOX-SCAN.md
echo   00-AGENT\LEARNING-REPORT.md
echo   00-AGENT\AUDIT-latest.md
pause
