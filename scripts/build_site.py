#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 Agent 知识库构建成单文件阅读版（离线、无 CDN、双击可开）。

用法：
    python3 build_site.py <知识库目录> [--out <输出.html>] [--all]

自动发现：
    AGENT.md            → 「入口」组
    00-AGENT/*.md       → 「Agent 骨架」组
    0N-*/ *.md          → 每个目录一组（正文）
    README.md           → 「关于」页

默认跳过工作文件（QUEUE / CHANGELOG / OPEN-QUESTIONS / REPORT / AUDIT / SCAN），
--all 可全部收录。

产出：
    <知识库目录>/index.html
"""
import os, re, sys, json, html, argparse, glob

try:
    import markdown as _md
except ImportError:
    _md = None          # 没有 markdown 库时走内置简易渲染器，零依赖可用
if os.environ.get("KB_NO_MD"):
    _md = None

try:
    import yaml
except ImportError:
    yaml = None

SKIP_PAT = re.compile(r"(QUEUE|CHANGELOG|OPEN-QUESTIONS|REPORT|AUDIT|SCAN|INBOX)", re.I)
TITLE_OK = re.compile(r"^# (.+)$", re.M)


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def strip_md(s):
    s = re.sub(r"```.*?```", " ", s, flags=re.S)
    s = re.sub(r"[#>*`|\-]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _inline(s):
    s = html.escape(s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', s)
    return s


def render_fallback(md_text):
    """零依赖简易渲染：标题/表格/列表/代码/引用，够读文档。"""
    lines = md_text.split("\n")
    out, para, i = [], [], 0

    def flush():
        if para:
            out.append("<p>" + _inline(" ".join(para)) + "</p>")
            para.clear()

    while i < len(lines):
        l = lines[i]
        if l.startswith("```"):
            flush()
            buf = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                buf.append(lines[i])
                i += 1
            out.append("<pre><code>" + html.escape("\n".join(buf)) + "</code></pre>")
            i += 1
            continue
        m = re.match(r"^(#{1,4}) (.+)$", l)
        if m:
            flush()
            n = len(m.group(1))
            out.append("<h%d>%s</h%d>" % (n, _inline(m.group(2)), n))
            i += 1
            continue
        if l.strip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|?[\s:\-|]+\|", lines[i + 1]):
            flush()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(lines[i])
                i += 1
            cells = [r.strip().strip("|").split("|") for r in rows]
            out.append("<table><thead><tr>" +
                       "".join("<th>%s</th>" % _inline(c.strip()) for c in cells[0]) +
                       "</tr></thead><tbody>")
            for r in cells[2:]:
                out.append("<tr>" + "".join("<td>%s</td>" % _inline(c.strip()) for c in r) + "</tr>")
            out.append("</tbody></table>")
            continue
        if re.match(r"^\s*[-*] ", l):
            flush()
            out.append("<ul>")
            while i < len(lines) and re.match(r"^\s*[-*] ", lines[i]):
                out.append("<li>%s</li>" % _inline(re.sub(r"^\s*[-*] ", "", lines[i])))
                i += 1
            out.append("</ul>")
            continue
        if re.match(r"^\s*\d+\. ", l):
            flush()
            out.append("<ol>")
            while i < len(lines) and re.match(r"^\s*\d+\. ", lines[i]):
                out.append("<li>%s</li>" % _inline(re.sub(r"^\s*\d+\. ", "", lines[i])))
                i += 1
            out.append("</ol>")
            continue
        if l.strip().startswith(">"):
            flush()
            out.append("<blockquote>" + _inline(l.strip().lstrip(">").strip()) + "</blockquote>")
            i += 1
            continue
        if l.strip() in ("---", "***"):
            flush()
            out.append("<hr>")
            i += 1
            continue
        if not l.strip():
            flush()
            i += 1
            continue
        para.append(l.strip())
        i += 1
    flush()
    return "\n".join(out)


def render(md_text):
    body = re.sub(r"^# .+\n", "", md_text, count=1)
    lines = body.split("\n")
    i = 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    j = i
    while j < len(lines) and lines[j].strip():
        j += 1
    if i < len(lines) and not lines[i].lstrip().startswith("|"):
        body = "\n".join(lines[:i] + lines[j:])
    body = re.sub(r"\n依据：", "\n\n**依据**：", body)
    body = re.sub(r"\n(R-\d+｜)", r"\n\n\1", body)
    if _md:
        out = _md.markdown(body, extensions=["tables", "fenced_code", "sane_lists"])
    else:
        out = render_fallback(body)
    toc = []

    def h2(m):
        title = re.sub(r"<[^>]+>", "", m.group(1)).strip()
        sid = "s%d" % (len(toc) + 1)
        toc.append((sid, title))
        return '<h2 id="%s">%s<a class="anchor" href="#%s">#</a></h2>' % (sid, m.group(1), sid)

    out = re.sub(r"<h2>(.*?)</h2>", h2, out, flags=re.S)
    out = out.replace("<table>", '<div class="table-wrap"><table>').replace("</table>", "</table></div>")
    return out, toc


def first_para(md_text):
    lines = md_text.splitlines()
    started = False
    for ln in lines:
        s = ln.strip()
        if not started:
            if s.startswith("#") or not s:
                continue
            started = True
        if not s:
            break
        return re.sub(r"[*`]", "", s)
    return ""


def discover(root, include_all=False):
    groups, pages = [], []

    def add(group, path, extra_desc=""):
        raw = read(path)
        if path.endswith((".yaml", ".yml")):
            title = os.path.basename(path)
            html_text = '<pre><code>' + html.escape(raw) + "</code></pre>"
            toc = []
        else:
            m = TITLE_OK.search(raw)
            title = m.group(1).strip() if m else os.path.basename(path)[:-3]
            html_text, toc = render(raw)
        gid = "g%d" % len(groups)
        pid = "%s-%d" % (gid, len(groups[-1]["items"]) + 1) if groups else "g0"
        page = {"id": pid, "group": group, "title": title, "nav": title,
                "desc": extra_desc or first_para(raw)[:120], "html": html_text,
                "toc": toc, "text": strip_md(raw)[:4000]}
        pages.append(page)
        groups[-1]["items"].append({"id": pid, "title": title})

    def new_group(name):
        groups.append({"name": name, "items": []})

    if os.path.exists(os.path.join(root, "AGENT.md")):
        new_group("入口")
        add("入口", os.path.join(root, "AGENT.md"), "Agent 常驻上下文：加载协议、模式判定、状态机、默认值。")

    agent_dir = os.path.join(root, "00-AGENT")
    if os.path.isdir(agent_dir):
        new_group("Agent 骨架")
        for fn in sorted(os.listdir(agent_dir)):
            if not fn.endswith((".md", ".yaml", ".yml")):
                continue
            if not include_all and SKIP_PAT.search(fn):
                continue
            add("Agent 骨架", os.path.join(agent_dir, fn))

    for d in sorted(glob.glob(os.path.join(root, "0[1-9]-*"))):
        if not os.path.isdir(d):
            continue
        name = os.path.basename(d)
        files = [f for f in sorted(os.listdir(d)) if f.endswith(".md") and not f.startswith("_")]
        if not files:
            continue
        new_group(name)
        for fn in files:
            add(name, os.path.join(d, fn))

    readme = os.path.join(root, "README.md")
    if os.path.exists(readme):
        new_group("关于")
        add("关于", readme, "这个库是什么、怎么用、边界在哪。")

    return groups, pages


def stats(root, pages):
    docs = [p for p in pages if re.match(r"^\d", p["group"])]
    words = sum(len(re.findall(r"[\u4e00-\u9fa5]", read(p) if False else "")) for p in [])
    words = 0
    for d in glob.glob(os.path.join(root, "0[1-9]-*", "*.md")):
        words += len(re.findall(r"[\u4e00-\u9fa5]", read(d)))
    rules, aps, routes = 0, 0, 0
    rp = os.path.join(root, "00-AGENT/RULES.md")
    ap = os.path.join(root, "00-AGENT/ANTI-PATTERNS.md")
    ix = os.path.join(root, "00-AGENT/INDEX.yaml")
    if os.path.exists(rp):
        rules = len(re.findall(r"^R-\d+｜", read(rp), re.M))
    if os.path.exists(ap):
        aps = len(re.findall(r"^###\s*AP-\d+", read(ap), re.M))
    if os.path.exists(ix):
        routes = len(re.findall(r"^\s*- id:\s*ROUTE-", read(ix), re.M))
    return {"docs": len(docs), "words": words, "rules": rules, "aps": aps, "routes": routes}


TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__NAME__</title>
<style>
:root{--bg:#fff;--fg:#111;--muted:#6b7280;--border:#e6e8eb;--side:#fbfbfb;--card:#fff;--hover:#f4f4f5;--active:#eeeef0;--accent:#0f766e;--accent-soft:#e6f4f1;--code-bg:#0f172a;--code-fg:#e2e8f0;--shadow:0 1px 2px rgba(0,0,0,.04),0 8px 24px rgba(0,0,0,.06)}
html[data-theme="dark"]{--bg:#0b0b0c;--fg:#e8e8e8;--muted:#9ca3af;--border:#26272b;--side:#0f1011;--card:#141517;--hover:#1b1c1f;--active:#232428;--accent:#5eead4;--accent-soft:#12302d;--code-bg:#111214;--code-fg:#d7dae0;--shadow:0 1px 2px rgba(0,0,0,.4),0 8px 24px rgba(0,0,0,.35)}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--fg);font-family:ui-sans-serif,system-ui,-apple-system,"Segoe UI",Inter,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;font-size:15.5px;line-height:1.75;-webkit-font-smoothing:antialiased}
a{color:inherit}code,pre{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
header.top{position:sticky;top:0;z-index:50;height:60px;display:flex;align-items:center;gap:18px;padding:0 20px;background:var(--bg);background:color-mix(in srgb,var(--bg) 88%,transparent);backdrop-filter:blur(12px);border-bottom:1px solid var(--border)}
.brand{display:flex;align-items:center;gap:10px;font-weight:650;font-size:15px;white-space:nowrap;text-decoration:none}
.logo{width:26px;height:26px;border-radius:7px;background:linear-gradient(135deg,#0f766e,#115e59);color:#fff;display:grid;place-items:center;font-size:13px;font-weight:700}
.top-links{display:flex;gap:4px;margin-left:6px}
.top-links a{padding:6px 10px;border-radius:7px;font-size:13.5px;color:var(--muted);text-decoration:none}
.top-links a:hover{background:var(--hover);color:var(--fg)}
.top-right{margin-left:auto;display:flex;align-items:center;gap:8px}
.searchbtn{display:flex;align-items:center;gap:8px;min-width:200px;padding:7px 10px;border:1px solid var(--border);border-radius:8px;background:var(--bg);color:var(--muted);font-size:13px;cursor:pointer}
.searchbtn kbd{margin-left:auto;font-size:11px;border:1px solid var(--border);border-radius:4px;padding:1px 5px}
.sico{display:none;font-style:normal;font-size:18px}
.iconbtn{width:34px;height:34px;border:1px solid var(--border);border-radius:8px;background:transparent;color:var(--fg);display:grid;place-items:center;cursor:pointer;font-size:15px}
.iconbtn:hover{background:var(--hover)}.menubtn{display:none}
.shell{display:grid;grid-template-columns:276px minmax(0,1fr) 232px;max-width:1560px;margin:0 auto}
nav.side{position:sticky;top:60px;height:calc(100vh - 60px);overflow-y:auto;padding:22px 14px 60px;border-right:1px solid var(--border);background:var(--side)}
.navgroup{margin-bottom:18px}
.navgroup h4{margin:0 0 6px;padding:0 10px;font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);font-weight:600}
.navgroup a{display:block;padding:6px 10px;margin:1px 0;border-radius:7px;font-size:13.8px;color:#3f4247;text-decoration:none;line-height:1.45}
html[data-theme="dark"] .navgroup a{color:#b9bcc2}
.navgroup a:hover{background:var(--hover);color:var(--fg)}
.navgroup a.active{background:var(--active);color:var(--fg);font-weight:600}
.navgroup a.active::before{content:"";display:inline-block;width:3px;height:12px;border-radius:2px;background:var(--accent);margin-right:7px;vertical-align:-1px}
main{padding:44px 56px 80px;max-width:860px;width:100%}
.crumb{font-size:12.5px;color:var(--muted);margin-bottom:14px}.crumb span{margin:0 6px;opacity:.6}
h1{font-size:31px;line-height:1.28;letter-spacing:-.02em;margin:0 0 10px;font-weight:680}
.desc{color:var(--muted);font-size:15px;margin:0 0 28px;max-width:680px}
h2{font-size:21px;margin:44px 0 12px;font-weight:650;scroll-margin-top:80px}
h3{font-size:16.5px;margin:30px 0 8px;font-weight:650;scroll-margin-top:80px}
p{margin:12px 0}ul,ol{padding-left:22px;margin:12px 0}li{margin:5px 0}strong{font-weight:650}
a.anchor{opacity:0;margin-left:8px;color:var(--muted);text-decoration:none}h2:hover a.anchor{opacity:1}
code{background:var(--hover);padding:1.5px 5px;border-radius:5px;font-size:.88em}
pre{background:var(--code-bg);color:var(--code-fg);padding:18px 20px;border-radius:12px;overflow:auto;font-size:13.5px;line-height:1.65;position:relative}
pre code{background:none;padding:0;color:inherit}
.table-wrap{overflow-x:auto;border:1px solid var(--border);border-radius:10px;margin:18px 0}
table{width:100%;border-collapse:collapse;font-size:14px;line-height:1.6}
th{background:var(--side);text-align:left;font-weight:650;padding:9px 13px;border-bottom:1px solid var(--border);white-space:nowrap}
td{padding:9px 13px;border-bottom:1px solid var(--border);vertical-align:top}
tr:last-child td{border-bottom:none}
blockquote{margin:18px 0;padding:12px 16px;border-left:3px solid var(--accent);background:var(--accent-soft);border-radius:0 8px 8px 0}
blockquote p{margin:4px 0}hr{border:none;border-top:1px solid var(--border);margin:36px 0}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(235px,1fr));gap:14px;margin:26px 0}
.card{display:block;padding:18px;border:1px solid var(--border);border-radius:12px;background:var(--card);text-decoration:none;transition:.16s}
.card:hover{box-shadow:var(--shadow);transform:translateY(-1px)}
.card .ico{width:30px;height:30px;border-radius:8px;background:var(--accent-soft);color:var(--accent);display:grid;place-items:center;font-size:13px;margin-bottom:12px;font-weight:700}
.card b{display:block;font-size:14.5px;margin-bottom:4px}.card p{margin:0;font-size:13px;color:var(--muted);line-height:1.55}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:24px 0;border:1px solid var(--border);border-radius:12px;padding:18px 8px;background:var(--card)}
.stat{text-align:center}.stat b{display:block;font-size:21px}.stat span{font-size:12px;color:var(--muted)}
.pager{display:flex;gap:14px;margin-top:56px;padding-top:22px;border-top:1px solid var(--border)}
.pager a{flex:1;border:1px solid var(--border);border-radius:10px;padding:12px 14px;text-decoration:none}
.pager a:hover{background:var(--side)}
.pager small{display:block;font-size:11.5px;color:var(--muted);margin-bottom:3px}.pager b{font-size:14px}
aside.toc{position:sticky;top:60px;height:calc(100vh - 60px);overflow-y:auto;padding:46px 18px 60px}
aside.toc h5{margin:0 0 10px;font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}
aside.toc a{display:block;font-size:12.8px;color:var(--muted);text-decoration:none;padding:4px 0 4px 10px;border-left:1px solid var(--border);line-height:1.45}
aside.toc a:hover{color:var(--fg)}aside.toc a.on{color:var(--accent);border-left-color:var(--accent)}
.modal{position:fixed;inset:0;z-index:100;display:none;background:rgba(0,0,0,.35);padding-top:12vh}
.modal.open{display:block}
.searchbox{width:min(620px,92vw);margin:0 auto;background:var(--bg);border:1px solid var(--border);border-radius:14px;box-shadow:var(--shadow);overflow:hidden}
.searchbox input{width:100%;border:none;outline:none;padding:16px 18px;font-size:15px;background:transparent;color:var(--fg)}
.results{max-height:52vh;overflow:auto;border-top:1px solid var(--border)}
.results a{display:block;padding:11px 18px;text-decoration:none;border-bottom:1px solid var(--border)}
.results a:hover,.results a.sel{background:var(--hover)}
.results b{display:block;font-size:14px}.results span{font-size:12px;color:var(--muted)}
.empty{padding:22px 18px;color:var(--muted);font-size:13.5px}
@media(max-width:1180px){.shell{grid-template-columns:256px minmax(0,1fr)}aside.toc{display:none}main{padding:40px 40px 80px}}
@media(max-width:860px){.menubtn{display:grid}.top-links{display:none}.searchbtn{min-width:0;width:36px;padding:0;justify-content:center}.searchbtn span,.searchbtn kbd{display:none}.sico{display:inline}.shell{grid-template-columns:1fr}nav.side{position:fixed;left:0;top:60px;width:280px;z-index:60;transform:translateX(-102%);transition:.2s;box-shadow:var(--shadow)}nav.side.open{transform:none}main{padding:30px 22px 70px}h1{font-size:25px}.stats{grid-template-columns:repeat(2,1fr)}}
</style>
</head>
<body>
<header class="top">
  <button class="iconbtn menubtn" id="menuBtn">☰</button>
  <a class="brand" href="#/home"><span class="logo">__LOGO__</span>__NAME__</a>
  <div class="top-links">
    <a href="#/home">概览</a>
    <a href="#/__FIRST__">开始读</a>
  </div>
  <div class="top-right">
    <button class="searchbtn" id="searchBtn"><i class="sico">⌕</i><span>搜索文档…</span><kbd>⌘K</kbd></button>
    <button class="iconbtn" id="themeBtn">◐</button>
  </div>
</header>
<div class="shell">
  <nav class="side" id="side"></nav>
  <main id="main"></main>
  <aside class="toc" id="toc"></aside>
</div>
<div class="modal" id="modal"><div class="searchbox">
  <input id="q" placeholder="搜索标题或正文…" autocomplete="off">
  <div class="results" id="results"></div>
</div></div>
<script id="kb-data" type="application/json">__DATA__</script>
<script>
const DATA=JSON.parse(document.getElementById('kb-data').textContent);
const PAGES=DATA.pages, byId=Object.fromEntries(PAGES.map(p=>[p.id,p])), ORDER=PAGES.map(p=>p.id);
const HOME=DATA.home;
const side=document.getElementById('side');
side.innerHTML=DATA.groups.map(g=>`<div class="navgroup"><h4>${esc(g.name)}</h4>`+g.items.map(i=>`<a href="#/${i.id}" data-id="${i.id}">${esc(i.title)}</a>`).join('')+`</div>`).join('');
function esc(s){return (s||'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
function render(id){
  const p=byId[id]||byId['home'];
  const main=document.getElementById('main'), tocEl=document.getElementById('toc');
  document.querySelectorAll('.navgroup a').forEach(a=>a.classList.toggle('active',a.dataset.id===p.id));
  side.classList.remove('open');
  if(p.kind==='home'){ main.innerHTML=HOME; tocEl.innerHTML='<h5>本页</h5><a href="#s1" class="on">模块</a>'; window.scrollTo(0,0); return; }
  main.innerHTML=`<div class="crumb">${esc(p.group)}<span>/</span>${esc(p.title)}</div><h1>${esc(p.title)}</h1>`+(p.desc?`<p class="desc">${esc(p.desc)}</p>`:'')+`<div class="doc">${p.html}</div>`+pager(p.id);
  tocEl.innerHTML=p.toc.length?'<h5>本页目录</h5>'+p.toc.map(t=>`<a href="#${t[0]}">${esc(t[1])}</a>`).join(''):'';
  main.querySelectorAll('pre').forEach(pre=>{
    const b=document.createElement('button'); b.textContent='复制';
    b.style.cssText='position:absolute;right:10px;top:8px;font-size:11px;padding:3px 8px;border-radius:6px;border:1px solid #334155;background:#1e293b;color:#cbd5e1;cursor:pointer';
    b.onclick=()=>{const t=(pre.querySelector('code')||pre).innerText;navigator.clipboard.writeText(t).then(()=>{b.textContent='已复制';setTimeout(()=>b.textContent='复制',1200)})};
    pre.appendChild(b);
  });
  initSpy(); window.scrollTo(0,0);
}
function pager(id){const i=ORDER.indexOf(id),a=byId[ORDER[i-1]],b=byId[ORDER[i+1]];let h='<div class="pager">';
 h+=a?`<a href="#/${a.id}"><small>上一篇</small><b>${esc(a.title)}</b></a>`:'<span style="flex:1"></span>';
 h+=b?`<a href="#/${b.id}" style="text-align:right"><small>下一篇</small><b>${esc(b.title)}</b></a>`:'<span style="flex:1"></span>';
 return h+'</div>'}
let spy;
function initSpy(){if(spy)spy.disconnect();const links=[...document.querySelectorAll('#toc a')];if(!links.length)return;
 const map=new Map(links.map(a=>[a.getAttribute('href').slice(1),a]));
 links.forEach(a=>a.onclick=e=>{e.preventDefault();const el=document.getElementById(a.getAttribute('href').slice(1));if(el)el.scrollIntoView({behavior:'smooth'})});
 spy=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){links.forEach(l=>l.classList.remove('on'));const a=map.get(e.target.id);if(a)a.classList.add('on')}}),{rootMargin:'-70px 0px -70% 0px'});
 document.querySelectorAll('main h2[id]').forEach(h=>spy.observe(h))}
function go(){const h=location.hash||'';if(h.indexOf('#/')===0)render(h.slice(2))}
window.addEventListener('hashchange',go);
const root=document.documentElement,saved=localStorage.getItem('kb-theme');if(saved)root.dataset.theme=saved;
document.getElementById('themeBtn').onclick=()=>{root.dataset.theme=root.dataset.theme==='dark'?'light':'dark';localStorage.setItem('kb-theme',root.dataset.theme)};
document.getElementById('menuBtn').onclick=()=>document.getElementById('side').classList.toggle('open');
const modal=document.getElementById('modal'),q=document.getElementById('q'),results=document.getElementById('results');let sel=0,hits=[];
function openSearch(){modal.classList.add('open');q.value='';q.focus();draw('')}
function closeSearch(){modal.classList.remove('open')}
document.getElementById('searchBtn').onclick=openSearch;
modal.onclick=e=>{if(e.target===modal)closeSearch()};
document.addEventListener('keydown',e=>{
 if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='k'){e.preventDefault();modal.classList.contains('open')?closeSearch():openSearch()}
 if(e.key==='Escape')closeSearch(); if(!modal.classList.contains('open'))return;
 if(e.key==='ArrowDown'){e.preventDefault();sel=Math.min(sel+1,hits.length-1);paint()}
 if(e.key==='ArrowUp'){e.preventDefault();sel=Math.max(sel-1,0);paint()}
 if(e.key==='Enter'&&hits[sel]){location.hash='#/'+hits[sel].id;closeSearch()}});
q.oninput=()=>draw(q.value.trim());
function draw(kw){if(!kw){hits=PAGES.slice(0,8)}else{const k=kw.toLowerCase();
 hits=PAGES.map(p=>{let s=0;if(p.title.toLowerCase().includes(k))s+=10;if((p.desc||'').toLowerCase().includes(k))s+=4;if((p.text||'').toLowerCase().includes(k))s+=3;return{p,s}}).filter(x=>x.s>0).sort((a,b)=>b.s-a.s).slice(0,12).map(x=>x.p);
 if(!hits.length)hits=PAGES.slice(0,5)}
 sel=0;results.innerHTML=hits.length?hits.map((p,i)=>`<a href="#/${p.id}" class="${i===0?'sel':''}"><b>${esc(p.title)}</b><span>${esc(p.group)}</span></a>`).join(''):`<div class="empty">没有找到「${esc(kw)}」</div>`;
 results.querySelectorAll('a').forEach(a=>a.onclick=()=>closeSearch())}
function paint(){[...results.querySelectorAll('a')].forEach((a,i)=>a.classList.toggle('sel',i===sel))}
if(location.hash.indexOf('#/')===0){go()}else{render('home')}
</script>
</body>
</html>
"""


def build_home(name, groups, stats, pages):
    cards = []
    for g in groups:
        if not re.match(r"^\d", g["name"]) or not g["items"]:
            continue
        first = g["items"][0]
        p = next(x for x in pages if x["id"] == first["id"])
        cards.append(
            '<a class="card" href="#/%s"><div class="ico">%s</div><b>%s</b><p>%s</p></a>'
            % (first["id"], html.escape(g["name"][:2]), html.escape(g["name"]), html.escape((p["desc"] or "")[:70]))
        )
    body = (
        '<div class="crumb">概览</div><h1>%s</h1>'
        '<p class="desc">一套给 Agent 用的知识库：入口协议、硬规则、自检评分、反例库、路由表。左侧按模块读，⌘K 搜索。</p>'
        '<div class="stats"><div class="stat"><b>%d</b><span>篇正文</span></div>'
        '<div class="stat"><b>%d</b><span>条规则</span></div>'
        '<div class="stat"><b>%d</b><span>组反例</span></div>'
        '<div class="stat"><b>%d</b><span>条路由</span></div></div>'
        '<h2 id="s1">模块</h2><div class="cards">%s</div>'
    ) % (html.escape(name), stats["docs"], stats["rules"], stats["aps"], stats["routes"], "".join(cards))
    return body


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--out", default=None)
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args()
    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        sys.exit("目录不存在：%s" % root)

    name = os.path.basename(root.rstrip("/"))
    groups, pages = discover(root, args.all)
    if not pages:
        sys.exit("没有发现可收录的 .md")

    st = stats(root, pages)
    home_html = build_home(name, groups, st, pages)
    home = {"id": "home", "group": "概览", "title": name, "nav": "概览", "desc": "",
            "kind": "home", "html": "", "toc": [], "text": ""}
    pages.insert(0, home)

    first = groups[0]["items"][0]["id"] if groups and groups[0]["items"] else "home"
    tpl = (TEMPLATE.replace("__NAME__", html.escape(name))
           .replace("__LOGO__", html.escape(name[0] if name else "K"))
           .replace("__FIRST__", first))
    data = {"pages": pages, "groups": groups, "home": home_html}
    tpl = tpl.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))

    out = args.out or os.path.join(root, "index.html")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(tpl)
    print("pages: %d | %d KB | %s" % (len(pages), round(os.path.getsize(out) / 1024), out))


if __name__ == "__main__":
    main()
