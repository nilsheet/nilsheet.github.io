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
# Issue numbers are permanent: #1 is the oldest issue ever sent (Hoot, Sept 13, 2026).
# All issues from #1 are in content/, so nothing is missing before the first file.
MISSING_BEFORE_FIRST = 0
SITE_URL = os.environ.get("NILSHEET_URL", "https://nilsheet.github.io")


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
    # Public edition is neutral industry news: the marketplace section is just "Marketplace"
    # ("Competitor Intel" is FQ-edition only), and no sentence calls anyone a competitor.
    t = re.sub(r'(?mi)^(#{1,6}\s*)(?:\U0001f4ca\s*)?marketplace\s*/\s*competitor intel\s*$', '\\1\U0001f4ca Marketplace', t)
    t = re.sub(r'(?i)marketplace\s*/\s*competitor intel', 'Marketplace', t)
    # flattened issues: inline "🎯 FanQuake Angle ..." to end of paragraph
    t = re.sub(r'(\\U0001f3af|🎯)\s*FanQuake Angle.*?(?=\n\s*\n|$)', '', t, flags=re.S|re.I)
    # drop remaining sentences mentioning FanQuake or competitors
    def fix_para(p):
        if not re.search(r'fanquake|\bcompetitors?\b|\bTom\b(?:\'s)? (?:is|locks|branding)|Tom\'s branding|\bRandy\b(?![\s-]levine)', p, re.I): return p
        parts = re.split(r'(?<=[.!?])\s+(?=[A-Z"\*\(])', p)
        keep = [s for s in parts if not re.search(r'fanquake|\bcompetitors?\b|\bTom\b(?:\'s)? (?:is|locks|branding)|Tom\'s branding|\bRandy\b(?![\s-]levine)', s, re.I)]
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
    for n, i in enumerate(issues, 1):
        i["num"] = n + MISSING_BEFORE_FIRST
    return issues


def hook_from_title(t):
    h = t
    h = re.sub(r"^(Today in NIL|Morning NIL|NIL AM|NIL Daily|NIL Brief)\s*(\([^)]*\))?\s*[-—:–]+\s*", "", h, flags=re.I)
    h = re.sub(r"^(Sept?|Oct|Nov|Dec)\.? \d{1,2}( PM)?\s*(NIL)?\s*[-—:–]+\s*", "", h, flags=re.I)
    h = re.sub(r"\s*[-—–]\s*NIL brief,\s*\w+\.? \d{1,2}$", "", h, flags=re.I)
    h = re.sub(r"\s*[\[(](Sept?|Oct|Nov|Dec)\.? \d{1,2}[\])]$", "", h, flags=re.I)
    h = re.sub(r"^(Sept?|Oct|Nov|Dec)\.? \d{1,2}( PM)?\s*[-—:–]+\s*", "", h, flags=re.I)
    return h.strip() or t


def enrich(i):
    dek, nohead = split_issue(i["body"])
    hook = hook_from_title(i["title"])
    if dek and (dek.lower().startswith(hook.lower()[:25]) or len(dek) < 140):
        hook, dek = (dek if len(dek) < 120 else hook), ("" if len(dek) < 140 else dek)
    i["hook"], i["dek"], i["body_nohead"] = hook, dek, nohead
    return i


def nice_date(i):
    s = i["date"].strftime("%A, %B ") + str(i["date"].day) + i["date"].strftime(", %Y")
    return s + (" (PM)" if i["pm"] else "")


def short_date(i):
    return i["date"].strftime("%b ") + str(i["date"].day) + (" PM" if i["pm"] else "")


# ---------------- Theme (NIL SHEET dark design) ----------------
FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
         '<link href="https://fonts.googleapis.com/css2?family=Anton&family=Montserrat:wght@400;500;600;700;800&display=swap" rel="stylesheet">')
BUTTONDOWN = "https://buttondown.com/api/emails/embed-subscribe/nilsheetdaily"

ICONS = {
    "fire": "M12 3c1 4 5 5 5 10a5 5 0 0 1-10 0c0-2 1-3 2-4 0 2 1 3 2 3 0-3-1-6 1-9z",
    "gavel": "M14 4l6 6M11 7l6 6M12.5 5.5l-5 5M18.5 11.5l-5 5M10 13l-7 7M13 21h8",
    "deal": "M3 12l4-4 4 3 3-3 4 4 3-1M7 8l-3 7 5 4 3-2 3 2 5-4-3-7",
    "school": "M2 9l10-5 10 5-10 5zM6 11v5c3 2 9 2 12 0v-5M22 9v6",
    "chart": "M3 21h18M6 17V11M11 17V6M16 17v-8M21 17v-4",
    "shoe": "M3 16h18v3H3zM3 16l1-8 5 2 3-2 4 4 5 1v3",
    "dot": "M12 12m-4 0a4 4 0 1 0 8 0a4 4 0 1 0-8 0",
    "bolt": "M13 2L4 14h7l-1 8 9-12h-7z",
    "cal": "M4 6h16v14H4zM4 10h16M8 3v5M16 3v5",
    "whistle": "M3 10a6 6 0 1 0 12 0h6V7H9M7 10h.01",
    "swap": "M4 8h13l-4-4M20 16H7l4 4",
    "capitol": "M3 21h18M5 21V11M19 21V11M9 21V11M15 21V11M3 11h18L12 4z",
    "hash": "M5 9h14M5 15h14M10 4L8 20M16 4l-2 16",
}


def icon(name, size=26):
    return (f'<svg class="ico" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="{ICONS[name]}"/></svg>')


def sec_icon(title):
    t = title.lower()
    if "top" in t: return "fire"
    if "calendar" in t or "week ahead" in t: return "cal"
    if "coach" in t: return "whistle"
    if "portal" in t or "recruit" in t: return "swap"
    if "washington" in t or "states" in t: return "capitol"
    if "numbers" in t: return "hash"
    if "enforcement" in t or "conference" in t: return "gavel"
    if "business" in t: return "chart"
    if "high school" in t: return "school"
    if "policy" in t or "legal" in t or "court" in t: return "gavel"
    if "deal" in t: return "deal"
    if "collective" in t or "rev" in t: return "school"
    if "market" in t or "capital" in t or "intel" in t: return "chart"
    if "women" in t or "olympic" in t: return "shoe"
    if "quick" in t: return "bolt"
    return "dot"


ARCH_CATS = [("PCSA / Congress", ["pcsa"]), ("Courts", ["legal"]), ("Deals", ["deals"]),
             ("Rev-share / Cap", ["revshare", "csc"]), ("Collectives", ["collectives"]),
             ("High school", ["highschool"]), ("Women's sports", ["women"]), ("Marketplaces", ["marketplaces"])]


def issue_cats(story_list):
    from collections import Counter
    c = Counter()
    for s in story_list:
        for name, keys in ARCH_CATS:
            if any(k in s["g"] for k in keys):
                c[name] += 1
    return [n for n, _ in c.most_common()]


def wd(i):
    return i["date"].strftime("%a")


def numstr(i):
    return f'#{i["num"]:03d}'


def split_issue(body):
    """Return (dek, body_without_header) from an issue body."""
    lines = body.split("\n")
    dek = ""
    out = []
    skipped_head = False
    for ln in lines:
        s = ln.strip()
        if not skipped_head and re.match(r"^#{1,3}\s+(NIL Brief|Hoot NIL brief|Hoot NIL Brief)", s, re.I):
            skipped_head = True
            continue
        if not dek and re.match(r"^\*[^*].*\*$", s) and len(out) < 3:
            dek = _plain(s.strip("*"))
            continue
        out.append(ln)
    return dek, "\n".join(out).strip()


def excerpt(i, n=150):
    st = i.get("stories") or []
    if st:
        t = st[0]["h"] + " — " + st[0]["t"]
    else:
        t = _plain(i["body"])
    t = re.sub(r"\s+", " ", t)
    return t[:n].rsplit(" ", 1)[0] + "…" if len(t) > n else t


COUNTER_JS = ("<script>(function(){try{var ns='nilsheet-gh',p=location.pathname.replace(/\\/$/,'/index').replace(/\\.html$/,'').replace(/^\\//,'')||'index';"
    "p=p.replace(/[^A-Za-z0-9-]/g,'_');if(sessionStorage.getItem('nsv_'+p))return;sessionStorage.setItem('nsv_'+p,'1');"
    "var d=new Date().toLocaleDateString('en-CA',{timeZone:'America/New_York'});var k=['all','d-'+d,'p-'+p];"
    "if(/linkedin|lnkd/i.test(document.referrer)){k.push('li-all','li-'+d)}"
    "k.forEach(function(x){fetch('https://abacus.jasoncameron.dev/hit/'+ns+'/'+x,{keepalive:true}).catch(function(){})})}catch(e){}})();</script>")


# Visitor analytics (countries and referring sites): the GoatCounter account name, e.g. "nilsheet" for
# nilsheet.goatcounter.com. Leave empty to turn it off. Runs alongside COUNTER_JS, which stays as is.
GOATCOUNTER = "nilsheet"
# Names each visit's channel (LinkedIn, Facebook, Google, Email...) from a ?ref= or ?utm_source= tag, the app's
# built-in browser, or the referring site, and keeps it while the visitor moves around the site. Other referring
# sites are passed on as they are. On any error GoatCounter falls back to the plain referrer.
CHANNEL_JS = (r"""<script>window.goatcounter={referrer:function(r){try{"""
    r"""var S=[['LinkedIn',/(^|\.)(linkedin\.com|lnkd\.in)$|^com\.linkedin\.|^linkedin$/],['Facebook',/(^|\.)(facebook\.com|fb\.com|fb\.me|messenger\.com)$|^com\.facebook\.|^(facebook|fb)$/],"""
    r"""['Instagram',/(^|\.)instagram\.com$|^com\.instagram\.|^(instagram|ig)$/],['Threads',/(^|\.)threads\.(net|com)$|^threads$/],['X',/(^|\.)(twitter\.com|x\.com|t\.co)$|^com\.twitter\.|^(x|twitter)$/],"""
    r"""['TikTok',/(^|\.)tiktok\.com$|^com\.zhiliaoapp\.|^tiktok$/],['Bluesky',/(^|\.)bsky\.(app|social)$|^bluesky$/],['YouTube',/(^|\.)(youtube\.com|youtu\.be)$|^youtube$/],['Reddit',/(^|\.)reddit\.com$|^reddit$/],"""
    r"""['Email',/^(mail|outlook|webmail)\.|(^|\.)buttondown\.(com|email)$|^com\.google\.android\.gm$|^(email|newsletter|buttondown)$/],"""
    r"""['Google',/(^|\.)google\.[a-z.]+$|^com\.google\.android\.googlequicksearchbox$|^google$/],['Bing',/(^|\.)bing\.com$|^bing$/],['Yahoo',/(^|\.)search\.yahoo\.com$|^yahoo$/],['DuckDuckGo',/(^|\.)duckduckgo\.com$/]],"""
    r"""U=[['LinkedIn',/LinkedInApp/i],['Instagram',/Instagram/],['Threads',/Barcelona/],['Facebook',/FBAN|FBAV|FB_IAB/],['TikTok',/musical_ly|BytedanceWebview|TikTok/i],['X',/Twitter/]],"""
    r"""m=function(L,v){for(var i=0;i<L.length;i++)if(L[i][1].test(v))return L[i][0];return ''},"""
    r"""q=new URLSearchParams(location.search),t=(q.get('utm_source')||q.get('ref')||'').trim().toLowerCase(),h='';try{h=new URL(r).hostname.toLowerCase()}catch(e){}"""
    r"""var own=h===location.hostname,c=(t&&(m(S,t)||t))||m(U,navigator.userAgent)||(!own&&h&&m(S,h))||'',K='ns_src',v=c||(own?'':r||'');"""
    r"""try{if(v)sessionStorage.setItem(K,v);else if(own)v=sessionStorage.getItem(K)||''}catch(e){}return v}catch(e){return r}}};</script>""")
ANALYTICS_JS = (f'{CHANNEL_JS}<script data-goatcounter="https://{GOATCOUNTER}.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>'
                if GOATCOUNTER else "")


def head_html(title, desc, depth, og_image=None, url=None):
    up = "../" * depth
    og = ""
    if og_image:
        og += f'<meta property="og:image" content="{og_image}"><meta name="twitter:image" content="{og_image}"><meta name="twitter:card" content="summary_large_image">'
    if url:
        og += f'<meta property="og:url" content="{url}">'
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{html.escape(title)}</title><meta name="description" content="{html.escape(desc)}">'
            f'<meta property="og:title" content="{html.escape(title)}"><meta property="og:description" content="{html.escape(desc)}">'
            f'<meta name="theme-color" content="#000000">{og}'
            f'<link rel="alternate" type="application/rss+xml" title="NIL SHEET" href="{up}feed.xml">'
            f'{FONTS}<link rel="stylesheet" href="{up}style.css">{COUNTER_JS}{ANALYTICS_JS}</head><body>')


def fq_mark(up):
    try:
        b = json.load(open(os.path.join(ROOT, "brand.json")))
    except Exception:
        b = {"fanquake_mark": True, "fanquake_link": False}
    if not b.get("fanquake_mark", True):
        return ""
    inner = f'<span>In partnership with</span><img src="{up}assets/fq-logo-silver.png" alt="FanQuake">'
    if b.get("fanquake_link"):
        return f'<a class="fqp" href="{b.get("fanquake_url","https://www.fanquake.com")}" target="_blank" rel="noopener">{inner}</a>'
    return f'<span class="fqp">{inner}</span>'


def topbar(depth):
    up = "../" * depth
    return (f'<header class="top"><div class="wrap"><a class="logo" href="{up}index.html">NIL<b>SHEET</b></a>'
            + fq_mark(up) +
            f'<nav>'
            f'<a href="{up}index.html#charts">Charts</a><a class="keep" href="{up}search.html">Search</a>'
            f'<a href="{up}index.html#archive">Archive</a>' + (f'<a class="keep navcounsel" href="{up}counsel.html">Counsel</a>' if load_promo() else '') +
            f'<a class="btn" href="#subscribe">Subscribe</a></nav></div></header>')


def ticker(issues, depth):
    up = "../" * depth
    items = "".join(f'<span><b>{html.escape(short_date(i))}</b><a href="{up}issues/{i["slug"]}.html">'
                    f'{html.escape(i["hook"])}</a></span>' for i in issues[:14])
    return f'<div class="ticker"><div class="run">{items}</div></div>'


SUB_ONSUBMIT = ("window.open('', 'bdpop', 'width=520,height=640');var f=this;setTimeout(function(){f.innerHTML="
                "'<div class=&quot;subok&quot;>Almost there. Check your inbox and click the confirm link.</div>'},400)")


def sub_form(cls="subf", placeholder="you@school.edu", label="Subscribe", tag="website"):
    return (f'<form class="{cls}" action="{BUTTONDOWN}" method="post" target="bdpop" onsubmit="{SUB_ONSUBMIT}">'
            f'<input type="hidden" name="tag" value="{tag}"><input type="hidden" name="embed" value="1">'
            f'<input type="email" name="email" required placeholder="{placeholder}" aria-label="Email address">'
            f'<button class="btn" type="submit">{label}</button></form>')


def subscribe_block():
    return ('<section class="sub" id="subscribe"><div><div class="kicker">7 days a week · 7 AM ET · Free</div><h3>Get it in your inbox</h3>'
            '<p>The daily NIL brief: Congress, courts, deals, collectives, marketplaces. Five minutes, zero fluff.</p></div>'
            + sub_form() + '</section>')


def sub_strip():
    return ('<div class="substrip"><div><b>Get NIL SHEET at 7 AM.</b> <span>Free, daily, every story sourced.</span></div>'
            + sub_form("subf mini", "Your email", "Subscribe", "issue-page") + '</div>')


def sub_card():
    return ('<div class="subcard"><div class="kicker">Free · Daily · 7 AM ET</div><b>Get NIL SHEET in your inbox</b>'
            + sub_form("subf stack", "you@school.edu", "Subscribe", "sidebar") + '</div>')


def share_bar(i, where="top"):
    from urllib.parse import quote
    url = f'{SITE_URL}/issues/{i["slug"]}.html'
    title = f'NIL Sheet {numstr(i)}: {i["hook"]}'
    u, t = quote(url, safe=""), quote(title, safe="")
    mail = quote(f'{title}\n\n{i["dek"] or ""}\n\n{url}', safe="")
    lbl = "Share this issue" if where == "top" else "Know someone who follows NIL? Pass it on"
    return (f'<div class="sharebar {where}"><span class="sl">{lbl}</span>'
            f'<a class="sh" href="https://www.linkedin.com/sharing/share-offsite/?url={u}" target="_blank" rel="noopener">LinkedIn</a>'
            f'<a class="sh" href="https://x.com/intent/post?text={t}&url={u}" target="_blank" rel="noopener">X</a>'
            f'<a class="sh" href="mailto:?subject={t}&body={mail}">Email</a>'
            f'<button class="sh" type="button" onclick="var b=this;navigator.clipboard.writeText(\'{url}\').then(function(){{b.textContent=\'Link copied\';setTimeout(function(){{b.textContent=\'Copy link\'}},1800)}})">Copy link</button>'
            '</div>')


def mobile_bar():
    return ('<div class="mbar" id="mbar"><span>Get the daily NIL brief</span><a class="btn" href="#subscribe">Subscribe</a>'
            '<button aria-label="Close" onclick="this.parentNode.remove();try{sessionStorage.mb=1}catch(e){}">×</button></div>'
            "<script>(function(){var b=document.getElementById('mbar');try{if(sessionStorage.mb){b.remove();return}}catch(e){}"
            "addEventListener('scroll',function(){if(document.body.contains(b))b.classList.toggle('on',scrollY>700)},{passive:true})})()</script>")


def load_promo():
    p = os.path.join(ROOT, "promo.json")
    if not os.path.exists(p):
        return None
    d = json.load(open(p, encoding="utf-8"))
    return d if d.get("enabled") else None


def promo_hook(promo, i=None):
    hooks = promo.get("hooks") or [""]
    n = i["num"] if i else 0
    return hooks[n % len(hooks)]


def promo_block(promo, i=None, variant="wide"):
    if not promo:
        return ""
    hook = html.escape(promo_hook(promo, i))
    cta = ('<div class="adcta"><a class="btn" href="{UP}counsel.html#pricing">Opinions from $349 →</a>'
           f'<a class="lnk adsub" href="{html.escape(offer_url(promo, "calendly_url"))}" target="_blank" rel="noopener">or book a free 15-min call</a></div>')
    pills = "".join(f"<span>{html.escape(x)}</span>" for x in promo.get("services", []))
    pills = f'<div class="pills">{pills}</div>' if pills else ""
    if variant == "side":
        return ('<aside class="desk side-desk"><div class="adl">' + html.escape(promo.get("label", "Advertisement")) + '</div>'
                f'<div class="kicker">{html.escape(promo["kicker"])}</div><h3>{hook}</h3>'
                f'<p>{html.escape(promo.get("short") or promo["body"])}</p>{pills}{cta}'
                f'<small>{html.escape(promo["contact"])}</small></aside>')
    return ('<aside class="desk"><div><div class="adl">' + html.escape(promo.get("label", "Advertisement")) + '</div>'
            f'<div class="kicker">{html.escape(promo["kicker"])}</div><h3>{hook}</h3>'
            f'<p>{html.escape(promo["body"])}</p>{pills}<small>{html.escape(promo["contact"])}<br>{html.escape(promo["disclaimer"])}</small></div>'
            f'{cta}</aside>')


def promo_email(promo, i):
    if not promo:
        return ""
    return ('<table role="presentation" width="100%" style="border:2px solid #9ccc00;margin:22px 0;"><tr><td style="padding:16px 18px;font-family:Arial,Helvetica,sans-serif;">'
            f'<p style="margin:0 0 4px;font-size:11px;color:#5b6170;">{html.escape(promo.get("label", "Advertisement"))} · {html.escape(promo["kicker"])}</p>'
            f'<p style="margin:0 0 8px;font-size:18px;font-weight:bold;color:#14161c;">{html.escape(promo_hook(promo, i))}</p>'
            f'<p style="margin:0 0 10px;font-size:14px;color:#333;">{html.escape(promo["body"])}</p>'
            + (f'<p style="margin:0 0 10px;font-size:13px;color:#14161c;"><strong>{" · ".join(html.escape(x) for x in promo.get("services", []))}</strong></p>' if promo.get("services") else "") +
            f'<p style="margin:0 0 8px;font-size:14px;"><a href="{SITE_URL}/counsel.html#pricing"><strong>Written opinions from $349 →</strong></a> · <a href="{html.escape(offer_url(promo, "calendly_url"))}">Book a free 15-min call</a> · {html.escape(promo["contact"])}</p>'
            f'<p style="margin:0;font-size:11px;color:#5b6170;">{html.escape(promo["disclaimer"])}</p></td></tr></table>')


def footer_html(depth):
    up = "../" * depth
    return ('<footer><div class="wrap">' + fq_mark(up) + '<br><br>'
            'NIL SHEET — Daily NIL intel. The meat, not the headlines.<br>'
            f'Independent NIL news analysis. Every item links to its original reporting. Not legal advice. · '
            f'<a href="{up}NIL_Brief_Archive.docx" style="color:var(--mute)">Download the archive (Word)</a> · '
            f'<a href="{up}feed.xml" style="color:var(--mute)">RSS</a></div></footer>')


def cover_src(i, depth):
    up = "../" * depth
    return f'{up}covers/{i["cover"]}' if i.get("cover") else ""


def card(i, depth, latest=False):
    up = "../" * depth
    cov = cover_src(i, depth)
    thumb = f'<div class="thumb"><img loading="lazy" src="{cov}" alt=""></div>' if cov else ""
    tags = "".join(f"<span>{html.escape(t)}</span>" for t in i["cats"][:3])
    cls = "card latest-card" if latest else "card"
    badge = '<span class="badge">Latest</span>' if latest else f'<span>{wd(i)} · {html.escape(short_date(i))}</span>'
    return (f'<a class="{cls}" data-slug="{i["slug"]}" data-t="{html.escape("|".join(i["cats"]))}" href="{up}issues/{i["slug"]}.html">{thumb}'
            f'<div class="d">{badge}<span class="num">{numstr(i)}</span></div>'
            f'<h4>{html.escape(i["hook"])}</h4><p>{html.escape(excerpt(i))}</p><div class="tags">{tags}</div></a>')


def archive_grid(newest, depth):
    return '<div class="grid">' + "".join(card(i, depth, latest=(i is newest[0])) for i in newest) + "</div>"


ARCH_JS = """
let idx={},cat='';const q=document.getElementById('q');
fetch('search-index.json').then(r=>r.json()).then(j=>{for(const s of j){idx[s.s]=(idx[s.s]||'')+' '+(s.h+' '+s.t).toLowerCase()}});
function run(){const s=q.value.trim().toLowerCase();let any=0;
document.querySelectorAll('#arch .card').forEach(c=>{const t=idx[c.dataset.slug]||'';const ok=(!s||t.includes(s)||c.textContent.toLowerCase().includes(s))&&(!cat||c.dataset.t.split('|').includes(cat));c.style.display=ok?'':'none';if(ok)any=1});
document.getElementById('none').style.display=any?'none':''}
q.addEventListener('input',run);
document.querySelectorAll('#archive .chip').forEach(b=>b.onclick=()=>{document.querySelectorAll('#archive .chip').forEach(x=>x.classList.remove('on'));b.classList.add('on');cat=b.dataset.c;run()});
"""


def charts_html(depth, compact=False):
    p = os.path.join(ROOT, "charts.json")
    if not os.path.exists(p):
        return ""
    up = "../" * depth
    figs = []
    for c in json.load(open(p, encoding="utf-8")):
        mx = c.get("max") or max(r[1] for r in c["rows"])
        W = 380.0 if compact else 560.0
        h = 30 + 64 * len(c["rows"])
        parts = []
        for k, (label, val, txt) in enumerate(c["rows"]):
            y = 44 + 64 * k
            w = max(4.0, W * val / mx)
            inside = w >= W * 0.93
            tx = (W - 90.0 if inside else w + 10)
            parts.append(f'<text x="0" y="{y - 10}" class="cl">{html.escape(label)}</text>'
                         f'<rect x="0" y="{y}" width="{W:.0f}" height="22" fill="#151b22" rx="2"/>'
                         f'<rect class="bar" x="0" y="{y}" width="{w:.1f}" height="22" fill="{c["color"]}" rx="2" style="animation-delay:{0.12 * k:.2f}s"/>'
                         f'<text x="{tx:.1f}" y="{y + 17}" class="cv" fill="{"#000" if inside else "#e9edf1"}">{html.escape(txt)}</text>')
        src = ", ".join(f'<a href="{up}issues/{s}.html">{html.escape(t)}</a>' for s, t in c.get("source", []))
        figs.append(f'<figure class="chart"><figcaption><div class="kicker">{icon("chart", 16)} Chart</div>'
                    f'<h4>{html.escape(c["title"])}</h4><p>{html.escape(c["desc"])}</p></figcaption>'
                    f'<svg viewBox="0 0 {W + 40:.0f} {h}" width="100%" role="img" aria-label="{html.escape(c["title"])}">{"".join(parts)}</svg>'
                    f'<div class="csrc">{html.escape(c.get("prefix", ""))} Source: {src} {html.escape(c.get("note", ""))}</div></figure>')
    return ('<section id="charts" class="charts"><div class="kicker">By the numbers</div>'
            f'<h3 class="month" style="margin-top:12px">The charts</h3><div class="cgrid">{"".join(figs)}</div></section>')


def issue_body_html(i):
    """Pandoc HTML for the issue body, restyled into NIL SHEET sections + TOC."""
    content = pandoc(i["body_nohead"])
    toc, n = [], 0

    def sec(m):
        nonlocal n
        n += 1
        title = html.unescape(_plain(re.sub(r"<[^>]+>", "", m.group(2))))
        title = re.sub(r"^[^A-Za-z0-9]+", "", title).strip()
        ic = icon(sec_icon(title))
        tl = title.lower()
        cls = "sec compact" if ("quick" in tl or "calendar" in tl or "numbers" in tl) else "sec"
        toc.append(f'<a href="#s{n}">{icon(sec_icon(title), 18)} {html.escape(title)}</a>')
        return f'<h2 class="{cls}" id="s{n}"><span class="emo">{ic}</span>{html.escape(title)}</h2>'
    content = re.sub(r"<h([23])[^>]*>(.*?)</h\1>", sec, content, flags=re.S)
    content = re.sub(r"Why it matters:\s*", '<span class="wim">Why it matters</span>', content)
    content = content.replace("<a href=", '<a target="_blank" rel="noopener" href=')
    return content, "".join(toc), n


def issue_page(i, prev_i, next_i, promo):
    depth = 1
    body, toc, nsec = issue_body_html(i)
    if promo and nsec > 1:
        k = body.find('<h2 class="sec" id="s2"')
        body = body[:k] + promo_block(promo, i) + body[k:]
        placed = True
    else:
        placed = False
    words = len(_plain(i["body"]).split())
    meta = (f'<span>{max(1, round(words / 230))} min read</span><span>{len(i.get("stories") or [])} items</span>'
            + (f'<span>{html.escape(" · ".join(i["cats"][:4]))}</span>' if i["cats"] else ""))
    cov = cover_src(i, depth)
    cover = f'<div class="cover"><img src="{cov}" alt="{html.escape(i["hook"])}"></div>' if cov else ""
    pn = '<div class="pn">'
    pn += (f'<a href="{prev_i["slug"]}.html"><small>← Older · {numstr(prev_i)} · {html.escape(short_date(prev_i))}</small>{html.escape(prev_i["hook"])}</a>' if prev_i else "<span></span>")
    pn += (f'<a class="nx" href="{next_i["slug"]}.html"><small>Newer · {numstr(next_i)} · {html.escape(short_date(next_i))} →</small>{html.escape(next_i["hook"])}</a>' if next_i else "<span></span>")
    pn += "</div>"
    og = f'{SITE_URL}/covers/{i["cover"]}' if i.get("cover") else None
    return (head_html(f'{numstr(i)} · {i["hook"]} | NIL SHEET', i["dek"] or excerpt(i, 200), depth, og, f'{SITE_URL}/issues/{i["slug"]}.html')
            + '<div class="progress" id="pg"></div>' + topbar(depth) + '<div class="wrap">'
            + f'<section class="issue-head"><div class="kicker">Issue {numstr(i)} · {wd(i)} · {html.escape(i["date"].strftime("%b"))} {i["date"].day}, {i["date"].year}</div>'
            + f'<h1>{html.escape(i["hook"])}</h1>' + (f'<p class="dek">{html.escape(i["dek"])}</p>' if i["dek"] else "")
            + f'<div class="meta">{meta}</div>' + share_bar(i, "top") + '</section>' + cover
            + sub_strip()
            + (f'<div class="layout"><aside class="toc">{toc}{sub_card()}</aside><article class="body">{body}</article></div>' if nsec else f'<div class="layout" style="grid-template-columns:minmax(0,860px)"><article class="body">{body}</article></div>')
            + ("" if placed else promo_block(promo, i)) + share_bar(i, "bottom") + pn + subscribe_block() + '</div>' + footer_html(depth) + mobile_bar()
            + "<script>addEventListener('scroll',()=>{const h=document.documentElement;document.getElementById('pg').style.width=(h.scrollTop/(h.scrollHeight-h.clientHeight)*100)+'%'})</script></body></html>").replace("{UP}", "../")


def home_page(issues, newest, n_stories, promo):
    latest = newest[0]
    words = sum(len(_plain(i["body"]).split()) for i in issues)
    wtxt = f"{round(words / 1000)}K" if words >= 1000 else str(words)
    first = issues[0]
    cov = cover_src(latest, 0)
    inthis = "".join(f'<li>{html.escape(s["h"])}</li>' for s in (latest.get("stories") or [])[:5])
    chips = '<button class="chip on" data-c="">All</button>' + "".join(f'<button class="chip" data-c="{html.escape(n)}">{html.escape(n)}</button>' for n, _ in ARCH_CATS)
    og = f'{SITE_URL}/covers/{latest["cover"]}' if latest.get("cover") else None
    return (head_html("NIL SHEET — Daily NIL intel", "Daily NIL intel. The meat, not the headlines.", 0, og, SITE_URL + "/")
            + topbar(0) + ticker(newest, 0) + '<div class="wrap">'
            + f'<section class="hero"><div class="kicker">● Live since {first["date"].strftime("%b")}. {first["date"].day}, {first["date"].year} · Daily at 7 AM ET</div>'
            + '<h1>The NIL brief that<br>reads the <em>whole</em> article.</h1>'
            + '<p class="lede">Congress, courts, collectives, deals and the platforms fighting over athlete money. Every item sourced, every number pulled from the actual reporting. Built for ADs, agents, brands, and anyone who has to know.</p>'
            + '<div class="herosub">' + sub_form("subf heroform", "Your email address", "Get the daily brief", "hero")
            + f'<a class="lnk" href="issues/{latest["slug"]}.html">or read today\'s {numstr(latest)} →</a></div>'
            + f'<div class="stats"><div class="stat"><div class="n">{latest["num"]}</div><div class="l">Issues</div></div>'
            + f'<div class="stat"><div class="n">{n_stories}</div><div class="l">Stories broken down</div></div>'
            + f'<div class="stat"><div class="n">{wtxt}</div><div class="l">Words of analysis</div></div>'
            + '<div class="stat"><div class="n">0</div><div class="l">Headline-only stubs</div></div></div></section>'
            + f'<section class="latest" id="latest"><div class="l"><span class="badge big">Latest issue</span> <span class="kicker" style="margin-left:10px">{wd(latest)} · {latest["date"].strftime("%b")} {latest["date"].day}, {latest["date"].year}</span>'
            + f'<a class="bignum" href="issues/{latest["slug"]}.html">{numstr(latest)}</a>'
            + f'<h2><a href="issues/{latest["slug"]}.html">{html.escape(latest["hook"])}</a></h2><p style="color:var(--mute)">{html.escape(excerpt(latest, 260))}</p>'
            + f'<a class="btn" href="issues/{latest["slug"]}.html">Read issue</a></div>'
            + '<div class="r">' + (f'<a href="issues/{latest["slug"]}.html" class="lcover"><img src="{cov}" alt=""></a>' if cov else "")
            + f'<div class="kicker">In this issue</div><ol>{inthis}</ol></div></section>'
            + promo_block(promo, None)
            + '<section id="archive"><div class="kicker">The archive</div>'
            + '<div class="tools" style="margin-top:14px"><input id="q" placeholder="Search every issue — try “PCSA”, “Opendorse”, “Big Ten”, “high school”…"></div>'
            + f'<div class="tools">{chips}</div><a class="deepsearch" href="search.html">Search individual stories and sources by topic →</a>'
            + f'<div id="arch">{archive_grid(newest, 0)}</div><p id="none" style="display:none;color:var(--mute)">No issues match.</p></section>'
            + charts_html(0)
            + subscribe_block() + '</div>' + footer_html(0) + mobile_bar() + f'<script>{ARCH_JS}</script></body></html>').replace("{UP}", "")


SERVICES = [
    ("Contracts", "Drafting and review of NIL, endorsement, sponsorship, licensing and revenue-share agreements, with a plain-English written opinion on the terms and the risks."),
    ("Counsel", "A lawyer to call when decisions come up: new offers, renewals, conduct clauses, exclusivity, and exactly what a deal commits you to."),
    ("Deal review", "Know the terms that move money before you sign: payment timing, payout holds, termination rights, exclusivity and usage rights."),
    ("Strategy", "A brand and deal plan built around your audience, your sport and the market, not just this year's offer."),
    ("Career planning", "Look past the next deal: eligibility windows, transfer decisions, the jump to the pros, and life after the game."),
    ("Expert network", "Need a financial advisor, CPA, agent, publicist or marketing team? Introductions to trusted specialists, so every part of your career is covered."),
]

WHO = [
    ("Athletes & families", "A lawyer to read the deal before you sign: revenue-share offers, NIL agreements, endorsement and licensing contracts. Flat-fee opinions, plain English."),
    ("Collectives", "Template agreements, deal-by-deal review and help keeping your contracts in line with NIL Go and College Sports Commission rules. Monthly retainer available."),
    ("Coaches", "Review of employment contracts, buyouts, and the NIL and roster-money terms that now sit inside them."),
    ("Brands & sponsors", "Athlete deal templates and review, so you know exactly what you are paying for and what the athlete must deliver."),
    ("Schools & programs", "Outside contract counsel for athletic departments without in-house NIL counsel: revenue-share agreements, policies and vendor contracts."),
    ("Agents & advisors", "Need a contracts lawyer for your clients? Referrals welcome, and Randall refers out what he does not handle."),
]


def offer_url(promo, key):
    u = promo.get(key) or ""
    return u or promo["cta_url"]


def offers_html(promo):
    cards = []
    for o in promo.get("offers", []):
        items = "".join(f"<li>{html.escape(x)}</li>" for x in o["items"])
        feat = " featured" if o.get("featured") else ""
        badge = '<span class="badge">Most popular</span>' if o.get("featured") else ""
        url = html.escape(offer_url(promo, o["url_key"]))
        cards.append(f'<div class="offer{feat}">{badge}<h4>{html.escape(o["name"])}</h4>'
                     f'<div class="price">{html.escape(o["price"])}<span>{html.escape(o["unit"])}</span></div>'
                     f'<p>{html.escape(o["desc"])}</p><ul>{items}</ul>'
                     f'<a class="btn" href="{url}" target="_blank" rel="noopener">{html.escape(o["cta"])} →</a></div>')
    return ('<div class="offers">' + "".join(cards) + '</div>'
            + (f'<p class="fine" style="margin-top:12px">{html.escape(promo.get("offer_note", ""))}</p>' if promo.get("offer_note") else ""))


def counsel_page(promo):
    if not promo:
        return None
    cta = f'<a class="btn" href="{html.escape(promo["cta_url"])}">{html.escape(promo["cta"])} →</a>'
    whohtml = "".join(f'<div class="svc"><h4>{html.escape(t)}</h4><p>{html.escape(d)}</p></div>' for t, d in WHO)
    svc = "".join(f'<div class="svc"><div class="kicker">{n:02d}</div><h4>{html.escape(t)}</h4><p>{html.escape(d)}</p></div>'
                  for n, (t, d) in enumerate(SERVICES, 1))
    who = "".join(f"<span>{w}</span>" for w in ["Athletes &amp; families", "Creators &amp; influencers", "Brands &amp; sponsors", "Collectives &amp; programs"])
    inner = (f'<section class="page-head counsel-head"><div class="kicker">{html.escape(promo.get("label", "Advertisement"))} · {html.escape(promo["kicker"])}</div>'
             '<h1>Your career, covered from <em>every</em> angle.</h1>'
             f'<p>{html.escape(promo["body"])}</p><div class="pills big">{who}</div>'
             f'<div class="ctarow">{cta}<span>{html.escape(promo["contact"])}</span></div></section>'
             f'<h3 class="month" id="pricing">Pricing</h3>{offers_html(promo)}'
             f'<h3 class="month" id="who">Who I work with</h3><div class="svcgrid">{whohtml}</div>'
             '<p class="fine" style="margin:10px 0 0">Kasper Law represents one side of any deal and runs a conflict check before taking on a matter.</p>'
             f'<h3 class="month">What you get</h3><div class="svcgrid">{svc}</div>'
             '<h3 class="month">How it works</h3><div class="steps">'
             '<div class="step"><b>1</b><h4>Send the deal or the question</h4><p>Email the contract, the offer or what you are trying to figure out.</p></div>'
             '<div class="step"><b>2</b><h4>Get a written opinion or a plan</h4><p>What the terms mean, where the risks are, and what to push back on.</p></div>'
             '<div class="step"><b>3</b><h4>Talk it through</h4><p>A call to walk through it, plan your next move, and line up any specialists you need.</p></div></div>'
             + f'<div class="ctarow" style="margin:30px 0 14px">{cta}<span>{html.escape(promo["contact"])}</span></div>'
             + f'<p class="fine">{html.escape(promo["disclaimer"])}</p>')
    return simple_page("Counsel | Kasper Law × NIL SHEET", "Contract review, counsel, strategy and career planning from Randall S. Kasper, Esq.", inner)


def simple_page(title, desc, inner, depth=0, script=""):
    return (head_html(title, desc, depth) + topbar(depth) + '<div class="wrap">' + inner + subscribe_block() + '</div>'
            + footer_html(depth) + mobile_bar() + (f"<script>{script}</script>" if script else "") + "</body></html>").replace("{UP}", "../" * depth)


COVER_HTML = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>
*{margin:0;box-sizing:border-box}body{width:1200px;height:630px;overflow:hidden;background:#000;font-family:Montserrat,sans-serif;color:#fff;position:relative}
.seats{position:absolute;left:-300px;right:-300px;top:120px;height:900px;transform:perspective(700px) rotateX(58deg);transform-origin:top;
background:repeating-linear-gradient(90deg,rgba(0,155,255,.0) 0 6px,rgba(0,155,255,.22) 6px 40px,rgba(0,155,255,.0) 40px 46px),
repeating-linear-gradient(0deg,rgba(0,0,0,.95) 0 14px,rgba(0,0,0,0) 14px 40px);opacity:.55}
.glow{position:absolute;inset:0;background:radial-gradient(700px 420px at 85% 0%,rgba(0,155,255,.28),transparent 60%),linear-gradient(90deg,rgba(0,0,0,.97) 0%,rgba(0,0,0,.75) 55%,rgba(0,0,0,.35) 100%)}
.bar{position:absolute;left:0;top:0;bottom:0;width:10px;background:#009BFF}
.top{position:absolute;left:60px;right:60px;top:44px;display:flex;justify-content:space-between;align-items:center}
.logo{font:400 40px/1 Anton;letter-spacing:2px}.logo b{color:#009BFF;font-weight:400}
.dt{font:600 20px/1 Montserrat,sans-serif;color:#A6A6A6;letter-spacing:2px;text-transform:uppercase}
.num{position:absolute;left:56px;top:110px;font:400 200px/1 Anton;color:#009BFF;letter-spacing:2px}
.t{position:absolute;left:62px;right:80px;top:330px;font:800 50px/1.1 Montserrat;letter-spacing:-.5px;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.fq{position:absolute;right:56px;bottom:30px;display:flex;align-items:center;gap:14px;font:600 15px/1 Montserrat,sans-serif;color:#A6A6A6;letter-spacing:2px;text-transform:uppercase}.fq img{height:80px}
.ft{position:absolute;left:62px;bottom:38px;font:600 17px/1 Montserrat,sans-serif;color:#A6A6A6;letter-spacing:2px;text-transform:uppercase}
</style></head><body><div class="seats"></div><div class="glow"></div><div class="bar"></div>
<div class="top"><div class="logo">NIL<b>SHEET</b></div><div class="dt">__DT__</div></div><div class="fq"><span>In partnership with</span><img src="__FQLOGO__"></div>
<div class="num">__NUM__</div><div class="t">__TITLE__</div><div class="ft">__FT__</div></body></html>"""


def chrome_bin():
    for b in ("google-chrome", "chromium", "chromium-browser", "google-chrome-stable"):
        for d in os.environ.get("PATH", "").split(os.pathsep):
            p = os.path.join(d, b)
            if os.path.exists(p):
                return p
    return None


def build_covers(issues):
    import hashlib
    import tempfile
    os.makedirs(os.path.join(ROOT, "covers"), exist_ok=True)
    chrome = chrome_bin()
    made = 0
    for i in issues:
        key = hashlib.sha1((i["hook"] + "|" + "|".join(i["cats"][:2]) + "|v3-fq").encode()).hexdigest()[:10]
        name = f'{i["slug"]}-{key}.png'
        path = os.path.join(ROOT, "covers", name)
        if not os.path.exists(path):
            if not chrome:
                old = [f for f in os.listdir(os.path.join(ROOT, "covers")) if f.startswith(i["slug"] + "-") and len(f) == len(name)]
                i["cover"] = old[0] if old else None
                continue
            doc = (COVER_HTML.replace("__DT__", f'{numstr(i)} · {i["date"].strftime("%b")} {i["date"].day}, {i["date"].year}')
                   .replace("__NUM__", numstr(i)).replace("__TITLE__", html.escape(i["hook"]))
                   .replace("__FT__", html.escape(" · ".join(["Daily NIL intel"] + i["cats"][:2])))
                   .replace("__FQLOGO__", "file://" + os.path.join(ROOT, "assets", "fq-logo-silver.png")))
            with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as f:
                f.write(doc)
                tmp = f.name
            subprocess.run([chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
                            "--window-size=1200,630", f"--screenshot={path}", "file://" + tmp],
                           capture_output=True, timeout=60)
            os.unlink(tmp)
            for f in os.listdir(os.path.join(ROOT, "covers")):  # drop stale covers for this issue
                if f.startswith(i["slug"] + "-") and f != name and len(f) == len(name):
                    os.remove(os.path.join(ROOT, "covers", f))
            made += 1
        i["cover"] = name if os.path.exists(path) else None
    return made


def build_feed(newest):
    items = []
    for i in newest[:30]:
        url = f'{SITE_URL}/issues/{i["slug"]}.html'
        pub = dt.datetime(i["date"].year, i["date"].month, i["date"].day, 12, 0).strftime("%a, %d %b %Y %H:%M:%S +0000")
        items.append(f'<item><title>{html.escape(numstr(i) + " · " + i["hook"])}</title><link>{url}</link><guid>{url}</guid>'
                     f'<pubDate>{pub}</pubDate><description>{html.escape(i["dek"] or excerpt(i, 300))}</description></item>')
    xml = ('<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>NIL SHEET</title>'
           f'<link>{SITE_URL}/</link><description>Daily NIL intel. The meat, not the headlines.</description>{"".join(items)}</channel></rss>')
    with open(os.path.join(ROOT, "feed.xml"), "w", encoding="utf-8") as f:
        f.write(xml)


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
    pe = promo_email(load_promo(), i)
    if pe:
        hs = [m.start() for m in re.finditer(r"<h3", content)]
        if len(hs) > 1:
            content = content[:hs[1]] + pe + content[hs[1]:]
        else:
            content += pe
    live = os.environ.get("NILSHEET_SITE_LIVE", "1") == "1"
    head = (f'NIL Sheet · Issue #{i["num"]} · {html.escape(nice_date(i))} · <a href="{url}">Read on the web</a> · '
            f'<a href="{SITE_URL}/archive.html">Full archive</a>') if live else f'NIL Sheet · Issue #{i["num"]} · {html.escape(nice_date(i))}'
    foot = (f'NIL Sheet · powered by FanQuake · <a href="{SITE_URL}">{SITE_URL.replace("https://", "")}</a>'
            if live else 'NIL Sheet · powered by FanQuake')
    return (f'<div style="font-family:Georgia,serif;font-size:15px;line-height:1.55;color:#14161c;max-width:720px;">'
            f'<p style="font-family:Arial,Helvetica,sans-serif;font-size:13px;color:#5b6170;margin:0 0 14px;">{head}</p>'
            f'{content}'
            f'<p style="font-family:Arial,Helvetica,sans-serif;font-size:12px;color:#5b6170;margin-top:24px;">{foot}</p></div>')


def build_docx(issues):
    chron = issues
    md = ["# NIL Brief Archive\n", f"*Issues #{chron[0]['num']} to #{chron[-1]['num']}, "
          f"{short_date(chron[0])} to {short_date(chron[-1])}, {chron[-1]['date'].year}. Oldest first.*\n",
          "## Issues in this archive\n"]
    for i in chron:
        md.append(f"- **#{i['num']}** · {i['title']}")
    md.append("")
    for i in chron:
        body = re.sub(r"(?m)^(#{1,5}) ", lambda m: "#" + m.group(1) + " ", i["body"])
        md.append(f"\n# #{i['num']} · {i['title']}\n\n{body}\n")
    ref = os.path.join(ROOT, "assets", "reference.docx")
    args = ["pandoc", "-f", "markdown", "-o", os.path.join(ROOT, "NIL_Brief_Archive.docx")]
    if os.path.exists(ref):
        args += ["--reference-doc", ref]
    subprocess.run(args, input="\n".join(md).encode(), check=True)


# ---------------- Search: every story in every issue, tagged by topic ----------------
TOPICS = [
    ("pcsa", "PCSA & Congress", r"\bPCSA\b|Protect College Sports Act|SCORE Act|Congress|Senate|House (?:Rules|Republicans|Democrats|floor|vote|version|bill)|\bCruz\b|Cantwell|Scalise|lame[- ]duck"),
    ("csc", "CSC & NIL Go", r"College Sports Commission|\bCSC\b|NIL Go|clearinghouse|Deloitte"),
    ("revshare", "Revenue sharing & the cap", r"revenue[- ]shar|rev-share|House settlement|House v\.|salary cap|the cap\b|\bcap\b"),
    ("legal", "Lawsuits & eligibility", r"lawsuit|\bsue[sd]?\b|suing|injunction|\bjudge\b|\bcourt\b|litigation|eligib|antitrust"),
    ("conferences", "Conferences & realignment", r"\bSEC\b|Big Ten|\bACC\b|Big 12|Big East|realign|conference"),
    ("portal", "Transfer portal & recruiting", r"\bportal\b|transfer|recruit|signing (?:period|day)|\bflip|commit"),
    ("coaches", "Coaches & buyouts", r"buyout|\bfired\b|coaching carousel|head coach|\bcoach(?:es)?\b"),
    ("collectives", "Collectives & boosters", r"collective|booster|donor"),
    ("deals", "Brand deals", r"\bdeal with\b|signs? .*NIL deal|endorse|sponsor|\bpartnership\b|brand"),
    ("women", "Women's & Olympic sports", r"women|Olympic|volleyball|softball|gymnast|\bWNBA\b|soccer"),
    ("highschool", "High school NIL", r"high school|\bHS\b|prep (?:NIL|athletes)"),
    ("marketplaces", "NIL marketplaces", r"Opendorse|INFLCR|Teamworks|\bMOGL\b|RallyFuel|\bOn3\b|marketplace|Agentiq|StreamU|Athletes\.org"),
    ("capital", "Private equity & investors", r"private equity|\bPE\b|RedBird|Otro|investor|\bVC\b|venture|super league|capital"),
    ("media", "Media rights & sponsorships", r"media[- ]rights|Learfield|Playfly|\bpatch\b|naming rights|TV deal|broadcast"),
    ("labor", "Agents, unions & employment", r"\bagents?\b|union|collective bargaining|\bCBA\b|employee"),
    ("betting", "Betting & gaming", r"sports ?betting|betting (?:policy|policies|integrity|scandal|line|market)|\bbets?\b on|gambl|sportsbook|DraftKings|FanDuel|prediction market|Kalshi"),
    ("basketball", "Basketball", r"basketball|\bMBB\b|\bWBB\b|Players Era|March Madness|NBA|G League"),
    ("football", "Football", r"football|quarterback|\bQB\b|College Football Playoff|\bCFP\b"),
]
_TOPIC_RX = [(k, n, re.compile(r, re.I)) for k, n, r in TOPICS]
_LINK_RX = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)|\((https?://[^)\s]+)\)")


def _despan(md):
    return re.sub(r"\[((?:[^\[\]]|\[[^\]]*\])+)\]\{[^}]*\}", r"\1", md)


def _plain(md, drop_links=False):
    md = _despan(md)
    if drop_links:
        md = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", "", md)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1", md)
    t = re.sub(r"\((https?://[^)]+)\)", "", t)
    t = re.sub(r"[*_`]+", "", t)
    t = t.replace("\\\\", "")
    t = re.sub(r"\\(.)", r"\1", t)
    t = t.replace("---", "—").replace(" -- ", " – ")
    return re.sub(r"\s+", " ", t).strip()


def stories(issue):
    """Split one issue into stories: each list item / paragraph under a ### section."""
    out, section = [], ""
    blocks, cur = [], []
    for ln in issue["body"].split("\n"):
        h = re.match(r"^#{2,6}\s+(.*)", ln)
        if h:
            if cur: blocks.append((section, "\n".join(cur))); cur = []
            section = _plain(h.group(1))
            continue
        if re.match(r"^\s*(?:[-*]|\d+\.)\s{1,4}\S", ln) and not ln.startswith("    "):
            if cur: blocks.append((section, "\n".join(cur)))
            cur = [re.sub(r"^\s*(?:[-*]|\d+\.)\s+", "", ln)]
        elif not ln.strip():
            if cur: blocks.append((section, "\n".join(cur))); cur = []
        else:
            cur.append(ln)
    if cur: blocks.append((section, "\n".join(cur)))
    for section, md in blocks:
        md = _despan(md)
        text = _plain(md)
        if len(text) < 80 or re.match(r"^-?\s*(NIL Sheet|Hoot)\b", text) or (not _LINK_RX.search(md) and re.match(r"^(Quiet|No (?:new|notable|significant))", text)):
            continue
        m = re.match(r"^\s*\*\*(.+?)\*\*", md, re.S)
        if m:
            headline = _plain(m.group(1))
        else:
            headline = re.split(r"(?<=[a-z0-9)\"”’][.!?])\s", text, maxsplit=1)[0]
            if len(headline) < 40 or len(headline) > 160:
                headline = text[:120].rsplit(" ", 1)[0] + "…"
        body = text[len(headline):].lstrip(" —-:·.") if text.startswith(headline) else text
        links = []
        for lm in _LINK_RX.finditer(md):
            url = lm.group(2) or lm.group(3)
            label = lm.group(1) or re.sub(r"^https?://(www\.)?", "", url).split("/")[0]
            if url not in [l[1] for l in links]:
                links.append([_plain(label), url])
        tagtext = _plain(md, drop_links=True)
        tags = [k for k, _, rx in _TOPIC_RX if rx.search(tagtext)]
        out.append({"n": issue["num"], "s": issue["slug"], "d": short_date(issue), "y": issue["date"].year,
                    "sec": re.sub(r"^[^A-Za-z]+", "", section), "h": headline, "t": body, "l": links, "g": tags})
    return out


SEARCH_JS = r"""
const TOPICS = __TOPICS__;
let DATA = [], topic = '', shown = 30;
const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function hl(text, terms){ let h = esc(text); for (const t of terms){ if(t.length<2) continue; h = h.replace(new RegExp('('+t.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')+')','gi'),'<mark>$1</mark>'); } return h; }
function snippet(t, terms){ if(!terms.length) return t.slice(0,320)+(t.length>320?'…':''); const lt=t.toLowerCase(); let i=-1; for(const x of terms){ i=lt.indexOf(x); if(i>=0) break; } if(i<0) return t.slice(0,320)+(t.length>320?'…':''); const a=Math.max(0,i-120); return (a?'…':'')+t.slice(a,a+320)+(a+320<t.length?'…':''); }
function render(){
  const q = $('#q').value.trim().toLowerCase();
  const terms = q ? q.split(/\s+/) : [];
  let res = DATA.filter(r => (!topic || r.g.includes(topic)) && terms.every(t => (r.h+' '+r.t+' '+r.sec+' '+r.l.map(l=>l[0]).join(' ')).toLowerCase().includes(t)));
  res.sort((a,b)=> b.n - a.n);
  const tname = topic ? TOPICS.find(t=>t[0]===topic)[1] : '';
  $('#count').textContent = res.length + (res.length===1?' story':' stories') + (tname?' in '+tname:'') + (q?' matching "'+$('#q').value.trim()+'"':'') + (res.length? ' · newest first':'');
  $('#results').innerHTML = res.slice(0, shown).map(r => {
    const frag = '#:~:text=' + encodeURIComponent(r.h.split(/\s+/).slice(0,6).join(' '));
    const src = r.l.length ? '<div class="src">Sources: ' + r.l.map(l=>'<a href="'+esc(l[1])+'" rel="noopener" target="_blank">'+esc(l[0])+'</a>').join(' · ') + '</div>' : '';
    const tags = r.g.map(g => '<button class="tag2" data-t="'+g+'">'+esc(TOPICS.find(t=>t[0]===g)[1])+'</button>').join('');
    return '<div class="res"><div class="meta2">Issue #'+r.n+' · '+esc(r.d)+(r.sec?' · '+esc(r.sec):'')+'</div>'
      + '<a class="hd" href="issues/'+r.s+'.html'+frag+'">'+hl(r.h, terms)+'</a>'
      + '<p>'+hl(snippet(r.t, terms), terms)+'</p>'+src+'<div class="rtags">'+tags+'</div></div>';
  }).join('') || '<p class="none">Nothing found. Try fewer words or another topic.</p>';
  $('#more').style.display = res.length > shown ? 'inline-block' : 'none';
}
function setTopic(t){ topic = (topic===t ? '' : t); shown = 30; document.querySelectorAll('.chip').forEach(c=>c.classList.toggle('on', c.dataset.t===topic)); render(); window.scrollTo({top:0}); }
$('#chips').innerHTML = '<button class="chip on" data-t="">All topics</button>' + TOPICS.map(t=>'<button class="chip" data-t="'+t[0]+'">'+esc(t[1])+'</button>').join('');
document.addEventListener('click', e => { const c = e.target.closest('.chip,.tag2'); if(c){ e.preventDefault(); setTopic(c.dataset.t); } });
$('#q').addEventListener('input', () => { shown = 30; render(); });
$('#more').addEventListener('click', () => { shown += 30; render(); });
const params = new URLSearchParams(location.search);
if (params.get('q')) $('#q').value = params.get('q');
fetch('search-index.json').then(r=>r.json()).then(d=>{ DATA=d; if(params.get('topic')) setTopic(params.get('topic')); else render(); })
  .catch(()=>{ $('#count').textContent = 'Search index could not load.'; });
"""

SEARCH_CSS = """
@media(max-width:600px){#chips{flex-wrap:nowrap;overflow-x:auto;padding-bottom:6px;margin-right:-20px}.chip{flex:none}}
.searchbar{display:flex;gap:10px;margin:0 0 14px}
.searchbar input{flex:1;font:16px -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;padding:12px 14px;border:1px solid var(--line);border-radius:8px;background:#fff}
#chips{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 18px}
.chip,.tag2{font:600 13px -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;border:1px solid var(--line);background:#fff;color:var(--ink);border-radius:999px;padding:7px 12px;cursor:pointer}
.chip.on{background:var(--navy);color:#fff;border-color:var(--navy)}
.tag2{font-size:11px;padding:3px 9px;color:var(--muted)}
#count{font:600 13px -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;color:var(--muted);margin:0 0 10px}
.res{background:#fff;border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin:0 0 12px}
.res .meta{font:700 12px -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;color:var(--accent);margin:0 0 4px}
.res .hd{font:700 17px/1.35 -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;color:var(--ink);text-decoration:none}
.res .hd:hover{color:#1d4ed8}
.res p{margin:6px 0 8px;font-size:15px;line-height:1.5}
.res .src{font:13px -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;color:var(--muted)}
.res .tags{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
mark{background:#ffe08a;padding:0 1px}
#more{font:600 14px -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;padding:10px 18px;border-radius:8px;border:1px solid var(--line);background:#fff;cursor:pointer}
.none{color:var(--muted)}
.homesearch{display:flex;gap:8px;margin:0 0 20px}
.homesearch input{flex:1;font:16px -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;padding:11px 14px;border:1px solid var(--line);border-radius:8px}
.homesearch button{font:700 14px -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;padding:0 16px;border:0;border-radius:8px;background:var(--navy);color:#fff}
"""


def build_search(issues):
    idx = []
    for i in issues:
        idx.extend(i["stories"])
    with open(os.path.join(ROOT, "search-index.json"), "w", encoding="utf-8") as f:
        json.dump(idx, f, ensure_ascii=False, separators=(",", ":"))
    js = SEARCH_JS.replace("__TOPICS__", json.dumps([[k, n] for k, n, _ in TOPICS]))
    inner = ('<section class="page-head"><div class="kicker">Search</div><h1>Every story. Every source.</h1>'
             f'<p>Search {len(idx)} stories across every issue, or pick a topic. Each result links to its issue and lists its sources.</p></section>'
             '<div class="tools"><input id="q" type="search" placeholder="Search: LSU, Opendorse, buyout, Big Ten cap…" autocomplete="off"></div>'
             '<div class="tools" id="chips"></div><div id="count">Loading…</div><div id="results"></div>'
             '<button id="more" class="btn" style="display:none">Show more</button>')
    with open(os.path.join(ROOT, "search.html"), "w", encoding="utf-8") as f:
        f.write(simple_page("Search | NIL SHEET", "Search every NIL SHEET story by topic or keyword.", inner, 0, js))
    return len(idx)


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "--email":
        # python3 build.py --email /tmp/full_issue.md out.html
        # Renders the FULL issue (FanQuake Angle included) for the private email. Not written to the site.
        raw = open(sys.argv[2], encoding="utf-8").read()
        first, _, body = raw.partition("\n")
        slug = os.path.basename(sys.argv[2])[:-3] if sys.argv[2].endswith(".md") else dt.date.today().isoformat()
        d = dt.date.fromisoformat(slug[:10])
        i = {"slug": slug, "date": d, "title": json.loads(first)["title"], "body": body.strip(), "pm": slug.endswith("-pm")}
        existing = {x["slug"]: x["num"] for x in load()}
        i["num"] = existing.get(slug) or (sum(1 for k in existing if k < slug) + 1 + MISSING_BEFORE_FIRST)
        print("ISSUE_NUMBER", i["num"])
        with open(sys.argv[3], "w", encoding="utf-8") as f:
            f.write(email_html(i))
        print("email written", sys.argv[3])
        return
    issues = load()
    if not issues:
        sys.exit("no issues")
    promo = load_promo()
    for i in issues:
        enrich(i)
        i["stories"] = stories(i)
        i["cats"] = issue_cats(i["stories"])
    made = build_covers(issues)
    newest = list(reversed(issues))
    os.makedirs(os.path.join(ROOT, "issues"), exist_ok=True)
    import shutil
    shutil.copy(os.path.join(ROOT, "assets", "style.css"), os.path.join(ROOT, "style.css"))
    for k, i in enumerate(issues):
        prev_i = issues[k - 1] if k > 0 else None
        next_i = issues[k + 1] if k + 1 < len(issues) else None
        with open(os.path.join(ROOT, "issues", f'{i["slug"]}.html'), "w", encoding="utf-8") as f:
            f.write(issue_page(i, prev_i, next_i, promo))
    n_stories = build_search(issues)
    with open(os.path.join(ROOT, "index.html"), "w", encoding="utf-8") as f:
        f.write(home_page(issues, newest, n_stories, promo))
    arc = ('<section class="page-head"><div class="kicker">The archive</div><h1>Every issue</h1>'
           f'<p>{numstr(issues[0])} through {numstr(newest[0])}, newest first. '
           '<a href="NIL_Brief_Archive.docx">Download the full archive (Word)</a> · <a href="search.html">Search stories by topic</a></p></section>'
           + archive_grid(newest, 0))
    with open(os.path.join(ROOT, "archive.html"), "w", encoding="utf-8") as f:
        f.write(simple_page("Archive | NIL SHEET", "Every NIL SHEET issue.", arc))
    if promo:
        th = ('<section class="page-head"><div class="kicker">Kasper Law · Payment received</div><h1>Thank you. Now send the deal.</h1>'
              '<p>Email the agreement (PDF or Word) to <a href="mailto:rkasperlaw@gmail.com?subject=Written%20Deal%20Opinion%20-%20contract">rkasperlaw@gmail.com</a> '
              'with the name of the other party. Randall runs a quick conflict check first. If he can\'t take the matter, your fee is refunded in full. '
              'Your written opinion arrives within 3 business days of receiving the agreement.</p>'
              '<div class="ctarow"><a class="btn" href="mailto:rkasperlaw@gmail.com?subject=Written%20Deal%20Opinion%20-%20contract">Email the agreement →</a>'
              '<span>rkasperlaw@gmail.com · 904.710.3350</span></div></section>')
        with open(os.path.join(ROOT, "thanks.html"), "w", encoding="utf-8") as f:
            f.write(simple_page("Thank you | Kasper Law", "Next steps for your written deal opinion.", th))
    elif os.path.exists(os.path.join(ROOT, "thanks.html")):
        os.remove(os.path.join(ROOT, "thanks.html"))  # Kasper Law sales turned off
    cp = counsel_page(promo)
    if cp:
        with open(os.path.join(ROOT, "counsel.html"), "w", encoding="utf-8") as f:
            f.write(cp)
    elif os.path.exists(os.path.join(ROOT, "counsel.html")):
        os.remove(os.path.join(ROOT, "counsel.html"))  # Kasper Law sales turned off
    build_feed(newest)
    open(os.path.join(ROOT, ".nojekyll"), "w").close()
    build_docx(issues)
    print(f"{made} covers rendered; {n_stories} stories indexed")
    print(f"built {len(issues)} issues; latest {newest[0]['slug']} ({numstr(newest[0])})")


if __name__ == "__main__":
    main()
