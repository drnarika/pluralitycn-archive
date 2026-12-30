#!/usr/bin/env python3
"""Compare the seed title list against the published mirror tree."""
import os, sys, urllib.parse

ROOT, TITLES = sys.argv[1], sys.argv[2]
files = set()
stubs = 0
for base, _, fs in os.walk(ROOT):
    for fn in fs:
        if not fn.endswith('.html'):
            continue
        rel = os.path.relpath(os.path.join(base, fn), ROOT).replace('\\', '/')[:-5]
        files.add(urllib.parse.unquote(rel))
        if 'http-equiv="refresh"' in open(os.path.join(base, fn), encoding='utf-8', errors='replace').read():
            stubs += 1

titles = [t.strip() for t in open(TITLES, encoding='utf-8') if t.strip()]
mapped = {t.replace(':', '/') for t in titles}
chrome = {'index', 'search', 'README'}
articles = files - chrome
missing = sorted(mapped - files)
print(f'html files        : {len(files)}  (redirect stubs: {stubs}, articles: {len(articles - mapped)})')
print(f'seed titles       : {len(titles)}')
print(f'articles on disk  : {len(articles)}')
print(f'missing from disk : {len(missing)}')
for m in missing:
    print('   -', m)
print(f'extra on disk     : {sorted(articles - mapped)[:8]}')
