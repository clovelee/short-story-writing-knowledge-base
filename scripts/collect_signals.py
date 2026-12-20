#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""抓取学习信号源到 inbox/（只收集，不判断、不入库）。

用法：
    python3 collect_signals.py --sources sources.yaml --out inbox

sources.yaml：
    sources:
      - name: 番茄短故事公告
        url: https://example.com/notice
        type: html
      - name: 某作者 RSS
        url: https://example.com/feed.xml
        type: rss

说明：
- 只抓标题、链接、摘要，不改知识库。
- 同一 URL 只抓一次（inbox/.seen.json 去重）。
- 网络失败不中断，最后汇总。
"""
import os, re, sys, json, hashlib, argparse, urllib.request, urllib.error
from datetime import date

UA = "Mozilla/5.0 (compatible; StoryKB/1.0)"
TIMEOUT = 15


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        raw = r.read()
        enc = r.headers.get_content_charset() or "utf-8"
    return raw.decode(enc, errors="ignore")


def strip_tags(s):
    s = re.sub(r"<script.*?</script>|<style.*?</style>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"&nbsp;|&amp;|&lt;|&gt;|&quot;", " ", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def parse_rss(xml):
    items = []
    for m in re.finditer(r"<item[^>]*>(.*?)</item>", xml, re.S | re.I):
        blk = m.group(1)
        t = re.search(r"<title[^>]*>(.*?)</title>", blk, re.S | re.I)
        l = re.search(r"<link[^>]*>(.*?)</link>", blk, re.S | re.I)
        d = re.search(r"<description[^>]*>(.*?)</description>", blk, re.S | re.I)
        items.append({
            "title": strip_tags(t.group(1)) if t else "(无标题)",
            "url": strip_tags(l.group(1)) if l else "",
            "summary": strip_tags(d.group(1))[:300] if d else "",
        })
    return items[:20]


def parse_html(html):
    title = ""
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
    if m:
        title = strip_tags(m.group(1))
    text = strip_tags(html)
    return [{"title": title or "(无标题)", "url": "", "summary": text[:1200]}]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sources", default="sources.yaml")
    ap.add_argument("--out", default="inbox")
    ap.add_argument("--seen", default="data/seen.json")
    args = ap.parse_args()

    import yaml
    with open(args.sources, encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    sources = cfg.get("sources", [])
    os.makedirs(args.out, exist_ok=True)

    seen_path = args.seen
    if os.path.dirname(seen_path):
        os.makedirs(os.path.dirname(seen_path), exist_ok=True)
    seen = {}
    if os.path.exists(seen_path):
        try:
            seen = json.load(open(seen_path, encoding="utf-8"))
        except Exception:
            seen = {}

    ok, fail, new = 0, [], 0
    for s in sources:
        name, url = s.get("name", "source"), s.get("url", "")
        typ = s.get("type", "html")
        if not url:
            continue
        try:
            body = fetch(url)
            items = parse_rss(body) if typ == "rss" else parse_html(body)
        except Exception as e:
            fail.append((name, str(e)[:80]))
            continue

        fresh = []
        for it in items:
            key = hashlib.sha1((it["url"] or it["title"]).encode()).hexdigest()
            if key in seen:
                continue
            seen[key] = date.today().isoformat()
            fresh.append(it)
        if not fresh:
            ok += 1
            continue

        new += len(fresh)
        fn = os.path.join(args.out, "%s-%s.md" % (date.today().isoformat(), re.sub(r"[^\w\u4e00-\u9fa5]+", "-", name)[:40]))
        with open(fn, "w", encoding="utf-8") as f:
            f.write("# %s\n\n" % name)
            f.write("> 来源：%s\n> 抓取日期：%s\n> 状态：未验证，入库前走 UPDATE-PROTOCOL S2–S5\n\n" % (url, date.today()))
            for it in fresh:
                f.write("## %s\n\n" % it["title"])
                if it["url"]:
                    f.write("链接：%s\n\n" % it["url"])
                if it["summary"]:
                    f.write("%s\n\n" % it["summary"])
        ok += 1

    json.dump(seen, open(seen_path, "w", encoding="utf-8"), ensure_ascii=False)
    print("成功 %d 源｜新增 %d 条｜失败 %d 源" % (ok, new, len(fail)))
    for n, e in fail:
        print("  ✗ %s：%s" % (n, e))


if __name__ == "__main__":
    main()
