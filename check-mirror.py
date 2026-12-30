#!/usr/bin/env python3
"""Static link and filename-portability checker for the extracted mirror: every
relative href/src and CSS url() must map to a real file on disk, nothing may
depend on the origin host, and filenames must be safe on Windows/macOS."""
import collections, os, re, sys, urllib.parse

ROOT = sys.argv[1] if len(sys.argv) > 1 else '/srv/pluralitycn-archive/mirror'
ATTR = re.compile(r'(?:src|href)="([^"]+)"')
WIN_BAD = set(':*?"<>|')
bad, external, checked, files = [], [], 0, 0
by_lower, win_illegal = collections.defaultdict(list), []

for base, dirs, fs in os.walk(ROOT):
    dirs[:] = [d for d in dirs if d != '.git']
    for fn in fs:
        p = os.path.join(base, fn)
        rel = os.path.relpath(p, ROOT).replace('\\', '/')
        by_lower[rel.lower()].append(rel)
        if any(c in rel for c in WIN_BAD):
            win_illegal.append(rel)
        if not fn.endswith('.html'):
            continue
        files += 1
        # JS/CSS templates contain href-like text that is not a document link
        html = re.sub(r'<(script|style)[^>]*>[\s\S]*?</\1>', '',
                      open(p, encoding='utf-8', errors='replace').read(), flags=re.I)
        for ref in ATTR.findall(html):
            if ref.startswith(('http://', 'https://', '//', 'data:', 'mailto:', '#', 'javascript:')):
                if ref.startswith(('http://', 'https://', '//')) and 'wiki.pluralitycn.com' in ref:
                    external.append((rel, ref))
                continue
            clean = urllib.parse.unquote(ref.split('#')[0].split('?')[0])
            if not clean:
                continue
            target = os.path.normpath(os.path.join(base, clean))
            checked += 1
            if not os.path.exists(target):
                bad.append((rel, ref))

case_dups = {k: v for k, v in by_lower.items() if len(v) > 1}
print(f'html files      : {files}')
print(f'relative refs    : {checked} | broken: {len(bad)}')
for b in bad[:20]:
    print('  BROKEN', b[0][:40], '->', b[1][:70])
print(f'absolute self-domain links left in pages: {len(external)}')
for e in external[:10]:
    print('  ABS', e[0][:34], '->', e[1][:70])
print(f'case collisions  : {len(case_dups)} | windows-illegal names: {len(win_illegal)}')
for _, v in sorted(case_dups.items())[:10]:
    print('  CASE', v)
for w in win_illegal[:10]:
    print('  WINBAD', w)

sizes = {}
for base, dirs, fs in os.walk(ROOT):
    dirs[:] = [d for d in dirs if d != '.git']
    for fn in fs:
        ext = fn.rsplit('.', 1)[-1].lower() if '.' in fn else '(none)'
        s = os.path.getsize(os.path.join(base, fn))
        a = sizes.setdefault(ext, [0, 0])
        a[0] += 1
        a[1] += s

# CSS references assets through url(); those targets must exist on disk too
CSS_URL = re.compile(r'url\(\s*(["\']?)([^\'")]+)\1\s*\)')
css_refs, css_bad = 0, []
for base, dirs, fs in os.walk(ROOT):
    dirs[:] = [d for d in dirs if d != '.git']
    for fn in fs:
        if not fn.endswith('.css'):
            continue
        p = os.path.join(base, fn)
        rel = os.path.relpath(p, ROOT)
        for u in CSS_URL.findall(open(p, encoding='utf-8', errors='replace').read()):
            t = u[1]
            if t.startswith(('data:', 'http://', 'https://', '//')):
                continue
            clean = urllib.parse.unquote(t.split('#')[0])
            css_refs += 1
            if not os.path.exists(os.path.normpath(os.path.join(base, clean))):
                css_bad.append((rel, t))
print(f'\ncss url() refs   : {css_refs} | broken: {len(css_bad)}')
for c in css_bad[:15]:
    print('  CSSMISS', c[0][:36], '->', c[1][:70])

print('\nby extension:')
for k, (n, b) in sorted(sizes.items(), key=lambda x: -x[1][1]):
    print(f'  {k:8} {n:5} files  {b/1024:8.1f} KiB')
print(f'TOTAL: {sum(b for _, b in sizes.values())/1048576:.2f} MiB')
sys.exit(1 if (bad or css_bad or external or case_dups or win_illegal) else 0)
