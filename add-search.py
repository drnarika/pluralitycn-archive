#!/usr/bin/env python3
"""Build the offline search index for the mirror: one JSON blob of page text.

search.html and README.html ship their own markup, so only the data is written here.
"""
import glob, html, json, os, re, sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else 'site'
TAG = re.compile(r'<(script|style)[^>]*>[\s\S]*?</\1>|<!--[\s\S]*?-->', re.I)
BLOCK = re.compile(r'</?(p|div|li|h[1-6]|tr|table|br|dt|dd|blockquote|section|article)[^>]*>', re.I)
ANY = re.compile(r'<[^>]+>')
MAX_TEXT = 6000
SKIP = ('index.html', 'README.html', 'search.html')

docs, stubs = [], 0
for p in sorted(glob.glob(os.path.join(ROOT, '**', '*.html'), recursive=True)):
    name = os.path.basename(p)
    if name in SKIP:
        continue
    raw = open(p, encoding='utf-8', errors='replace').read()
    if 'http-equiv="refresh"' in raw:
        stubs += 1
        continue
    m = re.search(r'<title>([^<]*)</title>', raw)
    title = html.unescape(m.group(1)).strip() if m else os.path.splitext(name)[0]
    t = BLOCK.sub('\n', TAG.sub(' ', raw))
    t = re.sub(r'\s+', ' ', html.unescape(ANY.sub(' ', t))).strip()[:MAX_TEXT]
    docs.append({'u': os.path.relpath(p, ROOT).replace('\\', '/'), 't': title, 'x': t})

out = os.path.join(ROOT, 'search-data.json')
open(out, 'w', encoding='utf-8').write(json.dumps(docs, ensure_ascii=False, separators=(',', ':')))
print(json.dumps({'indexed': len(docs), 'redirect_stubs': stubs,
                  'index_kib': round(os.path.getsize(out) / 1024)}))
