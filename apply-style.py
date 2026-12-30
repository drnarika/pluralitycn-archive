#!/usr/bin/env python3
"""Unify the mirror's look: restore the Citizen design-token stylesheet the scraper
never captured, and give every page one shared sheet.

Article pages keep the skin's own CSS and gain the missing tokens plus a small
archive nav bar; search.html and README.html link the same sheets. Idempotent:
pages already carrying the shared markup are left alone.
"""
import glob, os, re, sys, urllib.request

ROOT = sys.argv[1] if len(sys.argv) > 1 else 'site'
TOKENS = '_mw_/skins.citizen.tokens.css'
ARCHIVE = '_res_/archive.css'
CACHE = os.environ.get('TOKENS_CACHE', '/srv/pluralitycn-archive/tokens.css')
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/155.0.0.0 Safari/537.36')
OLD_BAR = re.compile(r'<div style="font:0\.86em system-ui;[\s\S]{0,400}?</div>')


def citizen_tokens():
    """mwoffliner drops this module, so take it from the live wiki (one request)."""
    import time
    if os.path.exists(CACHE) and time.time() - os.path.getmtime(CACHE) < 30 * 86400:
        src = open(CACHE, encoding='utf-8', errors='replace').read()
        if 'oklch' in src:
            return src
    url = ('https://wiki.pluralitycn.com/load.php?lang=zh-cn'
           '&modules=skins.citizen.tokens&only=styles&skin=citizen')
    req = urllib.request.Request(url, headers={'user-agent': UA, 'accept-encoding': 'identity'})
    src = urllib.request.urlopen(req, timeout=60).read().decode('utf-8', 'replace')
    if 'oklch' not in src:
        raise SystemExit('tokens fetch did not return the stylesheet')
    open(CACHE, 'w', encoding='utf-8').write(src)
    return src


src = citizen_tokens()
if '--color-primary-oklch__h' not in src:
    src += '\n:root{--color-primary-oklch__h:262}\n'
open(os.path.join(ROOT, TOKENS), 'w', encoding='utf-8').write(src)

ARCHIVE_CSS = """/* Shared chrome for the offline mirror: article pages, search and the README.
   Every colour and size comes from the Citizen tokens the wiki itself uses. */
.pw-navbar {
  background: var(--background-color-base-fixed, #fff);
  border-bottom: 1px solid var(--border-color-base, #a2a9b1);
  padding: .45em .9em;
  font-size: var(--font-size-small, .86rem);
  line-height: var(--line-height-small, 1.4);
  display: flex;
  gap: 1.1em;
  align-items: center;
}
.pw-navbar a { color: var(--color-base, #202122); text-decoration: none; opacity: .8 }
.pw-navbar a:hover { opacity: 1; text-decoration: underline }
.pw-navbar .pw-brand { margin-inline-end: auto; font-weight: 700; opacity: 1 }

.pw-page {
  max-width: 56rem;
  margin: 0 auto;
  padding: 1.2rem 1rem 4rem;
  color: var(--color-base, #202122);
  font-size: var(--font-size-medium, 1rem);
  line-height: var(--line-height-content, 1.65);
}
.pw-page h1 {
  font-size: var(--font-size-xx-large, 1.8rem);
  line-height: var(--line-height-xx-large, 1.3);
  font-weight: 700;
  border-bottom: 1px solid var(--border-color-base, #a2a9b1);
  padding-bottom: .3em;
  margin: .2em 0 .8em;
}
.pw-page h2 { font-size: var(--font-size-x-large, 1.25rem); margin-top: 1.8em }
.pw-page a { color: var(--color-progressive, #3366cc) }
.pw-page table { border-collapse: collapse; width: 100%; font-size: var(--font-size-small, .92rem) }
.pw-page th, .pw-page td { border: 1px solid var(--border-color-base, #a2a9b1); padding: .4em .6em; text-align: start }
.pw-page th { background: var(--background-color-neutral-subtle, #eaecf0) }
.pw-page code { background: var(--background-color-neutral-subtle, #f8f9fa); padding: .1em .3em }

.pw-search input[type=search] {
  width: 100%;
  box-sizing: border-box;
  padding: .6em .8em;
  font: inherit;
  font-size: var(--font-size-medium, 1rem);
  color: var(--color-base, #202122);
  background: var(--background-color-base, #fff);
  border: 1px solid var(--border-color-interactive, #72777d);
  border-radius: 4px;
}
.pw-search input[type=search]:focus {
  outline: 2px solid var(--color-progressive, #3366cc);
  outline-offset: 1px;
}
.pw-status { margin: .9em 0; font-size: var(--font-size-small, .9rem); color: var(--color-base--subtle, #54595d) }
.pw-hit {
  background: var(--background-color-base, #fff);
  border: 1px solid var(--border-color-base, #c8ccd1);
  border-radius: 4px;
  padding: .8em 1em;
  margin: .5em 0;
}
.pw-hit a { font-size: var(--font-size-medium, 1.05rem); color: var(--color-progressive, #3366cc); text-decoration: none }
.pw-hit a:hover { text-decoration: underline }
.pw-snippet {
  margin-top: .35em;
  font-size: var(--font-size-small, .9rem);
  color: var(--color-base--subtle, #3c434a);
  line-height: var(--line-height-small, 1.55);
}
.pw-snippet mark { background: var(--background-color-warning-subtle, #fef6a5); color: inherit }
"""
open(os.path.join(ROOT, ARCHIVE), 'w', encoding='utf-8').write(ARCHIVE_CSS)

NAV = ('<div class="pw-navbar"><a class="pw-brand" href="{d}index.html">多意识体中文百科 · 离线存档</a>'
       '<a href="{d}search.html">搜索</a><a href="{d}README.html">存档说明</a></div>')

patched = skipped = 0
for p in sorted(glob.glob(os.path.join(ROOT, '**', '*.html'), recursive=True)):
    raw = open(p, encoding='utf-8', errors='replace').read()
    if 'pw-navbar' in raw or 'http-equiv="refresh"' in raw or 'skins.citizen' not in raw:
        skipped += 1
        continue

    rel = os.path.relpath(p, ROOT).replace('\\', '/')
    up = '../' * (len(rel.split('/')) - 1)
    raw = OLD_BAR.sub('', raw, count=1)

    tag = f'<link rel="stylesheet" href="{up}{TOKENS}">'
    if TOKENS not in raw:
        m = re.search(r'<link[^>]*skins\.citizen[^>]*>', raw)
        raw = (raw[:m.start()] + tag + raw[m.start():]) if m else raw.replace('</head>', tag + '</head>', 1)
    if ARCHIVE not in raw:
        raw = raw.replace('</head>', f'<link rel="stylesheet" href="{up}{ARCHIVE}"></head>', 1)
    m = re.search(r'<body[^>]*>', raw, re.I)
    raw = raw[:m.end()] + NAV.format(d=up) + raw[m.end():]

    open(p, 'w', encoding='utf-8').write(raw)
    patched += 1

print(f'pages patched : {patched}  (left alone: {skipped})')
