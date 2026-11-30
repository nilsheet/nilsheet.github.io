#!/usr/bin/env python3
"""Build the NIL Sheet site from content/*.md.

Each content file is named YYYY-MM-DD.md (or YYYY-MM-DD-pm.md) and starts with
one JSON line {"title": "..."} followed by a blank line and the issue body in
Pandoc markdown.

Outputs (in the repo root, served by GitHub Pages):
  index.html                 latest issue + recent issues
  archive.html               every issue, newest first
  issues/<slug>.html         one page per issue
  NIL_Brief_Archive.docx     every issue in one Word file, oldest first

Usage: python3 build.py                                  (build the public site)
       python3 build.py --email FULL_ISSUE.md OUT.html    (private email HTML, FanQuake Angle kept)

The FanQuake Angle section is stripped from every public output and from content/*.md
on every build. Keep the full issue (with the angle) OUTSIDE the repo.
"""
import datetime as dt
import html
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
CONTENT = os.path.join(ROOT, "content")
SITE_URL = os.environ.get("NILSHEET_URL", "https://randyrockets33-star.github.io/nilsheet")


# ---- Public-safety filter: the FanQuake Angle (and other internal notes) never go on the site ----
SIGN = re.compile(r'^\s*(-\s*Hoot|-NIL Sheet|— Hoot|Hoot\s*[·|]|Sent from Hoot|- Hoot\b)', re.I)
def strip(text):
    lines = text.split('\n')
    out = []; skipping = False; level = 0
    for ln in lines:
        m = re.match(r'^(#{1,6})\s', ln)
        if m and 'fanquake angle' in ln.lower():
            skipping = True; level = len(m.group(1)); continue
        if skipping:
            m2 = re.match(r'^(#{1,6})\s', ln)
            if (m2 and len(m2.group(1)) <= level) or SIGN.match(ln):
                skipping = False
            else:
                continue
        out.append(ln)
    t = '\n'.join(out)
    # flattened issues: inline "🎯 FanQuake Angle ..." to end of paragraph
    t = re.sub(r'(\\U0001f3af|🎯)\s*FanQuake Angle.*?(?=\n\s*\n|$)', '', t, flags=re.S|re.I)
    # drop remaining sentences mentioning FanQuake
    def fix_para(p):
        if not re.search(r'fanquake|\bTom\b(?:\'s)? (?:is|locks|branding)|Tom\'s branding|\bRandy\b(?! Levine)', p, re.I): return p
        parts = re.split(r'(?<=[.!?])\s+(?=[A-Z"\*\(])', p)
        keep = [s for s in parts if not re.search(r'fanquake|\bTom\b(?:\'s)? (?:is|locks|branding)|Tom\'s branding|\bRandy\b(?! Levine)', s, re.I)]
        return ' '.join(keep)
    t = '\n'.join(fix_para(l) for l in t.split('\n'))
    t = re.sub(r'(?m)^\s*(\*\*)?Inbox:.*$', '', t)
    t = re.sub(r'\n{3,}', '\n\n', t)
    return t


def pandoc(md, to="html"):
    r = subprocess.run(["pandoc", "-f", "markdown", "-t", to, "--wrap=none"],
                       input=md.encode(), capture_output=True, check=True)
    return r.stdout.decode()


def load():
    issues = []
    for fn in sorted(os.listdir(CONTENT)):
        if not fn.endswith(".md"):
            continue
        slug = fn[:-3]
        raw = open(os.path.join(CONTENT, fn), encoding="utf-8").read()
        first, _, body = raw.partition("\n")
        meta = json.loads(first)
        clean = strip(body)
        if clean != body:  # never let internal sections sit in the public repo
            with open(os.path.join(CONTENT, fn), "w", encoding="utf-8") as f:
                f.write(first + "\n" + clean)
            body = clean
        d = dt.date.fromisoformat(slug[:10])
        issues.append({"slug": slug, "date": d, "title": meta["title"],
                       "body": body.strip(), "pm": slug.endswith("-pm")})
    issues.sort(key=lambda i: (i["date"], i["pm"], i["slug"]))
    return issues


def nice_date(i):
    s = i["date"].strftime("%A, %B ") + str(i["date"].day) + i["date"].strftime(", %Y")
    return s + (" (PM)" if i["pm"] else "")


def short_date(i):
    return i["date"].strftime("%b ") + str(i["date"].day) + (" PM" if i["pm"] else "")


CSS = """
:root{--ink:#14161c;--muted:#5b6170;--line:#e3e5ea;--bg:#f6f7f9;--card:#fff;--accent:#e0442b;--navy:#101828}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.6 Georgia,'Times New Roman',serif}
a{color:#1d4ed8}
header.top{background:var(--navy);color:#fff}
header.top .wrap{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:18px 20px}
.brand{font:800 24px/1 -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;letter-spacing:.5px;color:#fff;text-decoration:none}
.brand span{color:var(--accent)}
.tag{font:12px/1.3 -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;color:#aab1c2;text-transform:uppercase;letter-spacing:1.5px}
nav.links a{font:600 14px -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;color:#fff;text-decoration:none;margin-left:18px;opacity:.85}
nav.links a:hover{opacity:1}
.wrap{max-width:780px;margin:0 auto}
main .wrap{padding:28px 20px 60px}
article{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:30px 34px}
.kicker{font:700 12px -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;color:var(--accent);text-transform:uppercase;letter-spacing:1.5px;margin:0 0 6px}
h1.title{font:800 30px/1.2 -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;margin:0 0 18px}
article h2{font:700 20px/1.3 -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;margin:24px 0 8px}
article h3{font:700 18px/1.3 -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;margin:30px 0 10px;padding-top:18px;border-top:1px solid var(--line)}
article li{margin:0 0 14px}
article ul{padding-left:22px}
.pager{display:flex;justify-content:space-between;gap:12px;margin:22px 0 0;font:600 14px -apple-system,'Segoe UI',Helvetica,Arial,sans-serif}
.pager a{text-decoration:none}
h2.section{font:800 13px -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;text-transform:uppercase;letter-spacing:1.5px;color:var(--muted);margin:38px 0 10px}
ul.list{list-style:none;padding:0;margin:0;background:var(--card);border:1px solid var(--line);border-radius:10px}
ul.list li{border-top:1px solid var(--line);padding:12px 18px;display:flex;gap:16px}
ul.list li:first-child{border-top:0}
ul.list .d{flex:0 0 74px;font:700 13px/1.9 -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;color:var(--muted)}
ul.list a{text-decoration:none;color:var(--ink)}
ul.list a:hover{color:#1d4ed8}
.dl{display:inline-block;margin-top:14px;font:600 14px -apple-system,'Segoe UI',Helvetica,Arial,sans-serif}
footer{font:13px -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;color:var(--muted);text-align:center;padding:10px 20px 40px}
@media(max-width:600px){article{padding:22px 18px}h1.title{font-size:24px}nav.links a{margin-left:12px}.tag{display:none}}
"""


def page(title, body, depth=0):
    up = "../" * depth
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="NIL Sheet: a daily brief on college NIL, policy, deals and the business of college sports. Powered by FanQuake.">
<style>{CSS}</style></head><body>
<header class="top"><div class="wrap">
<div><a class="brand" href="{up}index.html">NIL <span>SHEET</span></a><div class="tag">Daily NIL intel · powered by FanQuake</div></div>
<nav class="links"><a href="{up}index.html">Latest</a><a href="{up}archive.html">Archive</a></nav>
</div></header>
<main><div class="wrap">{body}</div></main>
<footer>NIL Sheet · daily NIL brief · powered by FanQuake · sources linked in each story</footer>
</body></html>
"""


def issue_article(i, depth):
    content = pandoc(i["body"])
    return (f'<article><p class="kicker">{html.escape(nice_date(i))}</p>'
            f'<h1 class="title">{html.escape(i["title"])}</h1>{content}</article>')


def list_items(issues, depth):
    up = "../" * depth
    out = ['<ul class="list">']
    for i in issues:
        out.append(f'<li><span class="d">{html.escape(short_date(i))}</span>'
                   f'<a href="{up}issues/{i["slug"]}.html">{html.escape(i["title"])}</a></li>')
    out.append("</ul>")
    return "".join(out)


def email_html(i):
    content = pandoc(i["body"])
    url = f'{SITE_URL}/issues/{i["slug"]}.html'
    sty = {
        "<h2>": '<h2 style="font-family:Arial,Helvetica,sans-serif;font-size:20px;margin:20px 0 6px;">',
        "<h3>": '<h3 style="font-family:Arial,Helvetica,sans-serif;font-size:17px;margin:26px 0 8px;padding-top:14px;border-top:1px solid #e3e5ea;">',
        "<li>": '<li style="margin:0 0 12px;">',
        "<p>": '<p style="margin:0 0 12px;">',
    }
    for k, v in sty.items():
        content = content.replace(k, v)
    content = re.sub(r"<h([23]) id=\"[^\"]*\">", lambda m: sty[f"<h{m.group(1)}>"][:-1] + ">", content)
    live = os.environ.get("NILSHEET_SITE_LIVE", "1") == "1"
    head = (f'NIL Sheet · {html.escape(nice_date(i))} · <a href="{url}">Read on the web</a> · '
            f'<a href="{SITE_URL}/archive.html">Full archive</a>') if live else f'NIL Sheet · {html.escape(nice_date(i))}'
    foot = (f'NIL Sheet · powered by FanQuake · <a href="{SITE_URL}">{SITE_URL.replace("https://", "")}</a>'
            if live else 'NIL Sheet · powered by FanQuake')
    return (f'<div style="font-family:Georgia,serif;font-size:15px;line-height:1.55;color:#14161c;max-width:720px;">'
            f'<p style="font-family:Arial,Helvetica,sans-serif;font-size:13px;color:#5b6170;margin:0 0 14px;">{head}</p>'
            f'{content}'
            f'<p style="font-family:Arial,Helvetica,sans-serif;font-size:12px;color:#5b6170;margin-top:24px;">{foot}</p></div>')


def build_docx(issues):
    chron = issues
    md = ["# NIL Brief Archive\n", f"*All {len(chron)} issues, "
          f"{short_date(chron[0])} to {short_date(chron[-1])}, {chron[-1]['date'].year}. Oldest first.*\n",
          "## Issues in this archive\n"]
    for n, i in enumerate(chron, 1):
        md.append(f"{n}. {i['title']}")
    md.append("")
    for i in chron:
        body = re.sub(r"(?m)^(#{1,5}) ", lambda m: "#" + m.group(1) + " ", i["body"])
        md.append(f"\n# {i['title']}\n\n{body}\n")
    ref = os.path.join(ROOT, "assets", "reference.docx")
    args = ["pandoc", "-f", "markdown", "-o", os.path.join(ROOT, "NIL_Brief_Archive.docx")]
    if os.path.exists(ref):
        args += ["--reference-doc", ref]
    subprocess.run(args, input="\n".join(md).encode(), check=True)


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "--email":
        # python3 build.py --email /tmp/full_issue.md out.html
        # Renders the FULL issue (FanQuake Angle included) for the private email. Not written to the site.
        raw = open(sys.argv[2], encoding="utf-8").read()
        first, _, body = raw.partition("\n")
        slug = os.path.basename(sys.argv[2])[:-3] if sys.argv[2].endswith(".md") else dt.date.today().isoformat()
        d = dt.date.fromisoformat(slug[:10])
        i = {"slug": slug, "date": d, "title": json.loads(first)["title"], "body": body.strip(), "pm": slug.endswith("-pm")}
        with open(sys.argv[3], "w", encoding="utf-8") as f:
            f.write(email_html(i))
        print("email written", sys.argv[3])
        return
    issues = load()
    if not issues:
        sys.exit("no issues")
    newest = list(reversed(issues))
    os.makedirs(os.path.join(ROOT, "issues"), exist_ok=True)
    for idx, i in enumerate(issues):
        prev_i = issues[idx - 1] if idx > 0 else None
        next_i = issues[idx + 1] if idx + 1 < len(issues) else None
        pager = '<div class="pager">'
        pager += (f'<a href="{prev_i["slug"]}.html">&larr; {html.escape(short_date(prev_i))}</a>' if prev_i else "<span></span>")
        pager += '<a href="../archive.html">All issues</a>'
        pager += (f'<a href="{next_i["slug"]}.html">{html.escape(short_date(next_i))} &rarr;</a>' if next_i else "<span></span>")
        pager += "</div>"
        with open(os.path.join(ROOT, "issues", f'{i["slug"]}.html'), "w", encoding="utf-8") as f:
            f.write(page(f'{i["title"]} | NIL Sheet', issue_article(i, 1) + pager, depth=1))
    latest = newest[0]
    idx_body = (issue_article(latest, 0)
                + '<h2 class="section">Recent issues</h2>' + list_items(newest[1:15], 0)
                + '<a class="dl" href="archive.html">See all ' + str(len(issues)) + ' issues &rarr;</a>')
    with open(os.path.join(ROOT, "index.html"), "w", encoding="utf-8") as f:
        f.write(page("NIL Sheet | Daily NIL brief", idx_body))
    arc = ('<h1 class="title">Archive</h1>'
           f'<p>Every NIL Sheet issue, newest first. {len(issues)} issues since {short_date(issues[0])}, {issues[0]["date"].year}.</p>'
           '<a class="dl" href="NIL_Brief_Archive.docx">Download the full archive (Word)</a>'
           '<h2 class="section">All issues</h2>' + list_items(newest, 0))
    with open(os.path.join(ROOT, "archive.html"), "w", encoding="utf-8") as f:
        f.write(page("Archive | NIL Sheet", arc))
    open(os.path.join(ROOT, ".nojekyll"), "w").close()
    build_docx(issues)
    print(f"built {len(issues)} issues; latest {latest['slug']}")


if __name__ == "__main__":
    main()
