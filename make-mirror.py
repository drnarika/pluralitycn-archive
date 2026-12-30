#!/usr/bin/env python3
"""Extract the ZIM into a plain static site for GitHub Pages.

Starts from the main page plus every known title, follows internal links, and
writes reached articles and all assets into a directory tree. Everything is made
self-contained: relative refs are re-levelled, absolute self-domain URLs are
mapped onto local files, articles get a .html suffix, and the namespace colon
becomes a directory separator (':' cannot be checked out on Windows).
"""
import glob, os, posixpath, re, sys, urllib.parse
from libzim.reader import Archive

ZIM = sorted(glob.glob('/srv/pluralitycn-archive/out/pluralitycn-wiki*.zim'))[-1]
DEST = sys.argv[1] if len(sys.argv) > 1 else '/srv/pluralitycn-archive/mirror'
SEED_FILE = '/srv/pluralitycn-archive/titles.txt'
ar = Archive(ZIM)

ASSET = re.compile(r'\.(png|jpe?g|gif|svg|webp|css|js|woff2?|ttf|ico|otf|eot|map)$', re.I)
ATTR = re.compile(r'((?:src|href)=")([^"]+)(")')
SELF = ('https://wiki.pluralitycn.com', 'http://wiki.pluralitycn.com', '//wiki.pluralitycn.com')
MAIN = 'A/首页'


def entry(path):
    try:
        return ar.get_entry_by_path(path)
    except Exception:
        return None


def norm_path(zp):
    """libzim strips the namespace prefix from entry.path, so the same article can
    arrive as 'A/C-PTSD' or 'C-PTSD'; compare on a normalized form."""
    return zp[2:] if zp.startswith('A/') else zp


USED = {}
USED_CI = {}


def rel_of(zim_path):
    r = urllib.parse.unquote(zim_path)
    if r.startswith('A/'):
        r = r[2:]
    r = r.replace(':', '/')
    r = r if ASSET.search(r) else r + '.html'
    np = norm_path(zim_path)
    owner = USED.setdefault(r, np)
    if owner != np:
        raise SystemExit(f'filename collision: {r} from {zim_path} vs {owner}')
    ci_key = r.lower()
    prev = USED_CI.get(ci_key)
    if prev is None:
        USED_CI[ci_key] = (r, np)
        return r
    prev_r, prev_np = prev
    if prev_np == np:
        return prev_r
    e = entry(zim_path)
    if e is not None and e.is_redirect:
        # Windows/macOS checkouts are case-insensitive; drop duplicate redirect stubs
        # whose folded name is already claimed (article links resolve past redirects).
        return None
    raise SystemExit(f'case-insensitive filename collision: {r} ({zim_path}) vs {prev_r} ({prev_np})')


def safe(rel):
    if rel is None:
        return None
    rel = posixpath.normpath(rel).lstrip('/')
    return None if rel.startswith('..') else rel


def resolve(base_path, ref):
    clean = urllib.parse.unquote(ref.split('#')[0].split('?')[0])
    if clean.startswith('/'):
        return posixpath.normpath(clean[1:])
    return posixpath.normpath(posixpath.join(base_path.rsplit('/', 1)[0], clean))


def from_self(ref):
    """Map an absolute self-domain URL onto a ZIM entry path, or None."""
    url = ref if not ref.startswith('//') else 'https:' + ref
    u = urllib.parse.urlsplit(url)
    q = urllib.parse.parse_qs(u.query)
    if 'title' in q:
        cand = 'A/' + q['title'][0].replace('_', ' ')
        if entry(cand):
            return cand
    path = urllib.parse.unquote(u.path).lstrip('/')
    if not path:
        return MAIN
    for cand in ('A/' + path, 'A/' + path.replace('_', ' ')):
        if entry(cand):
            return cand
    return None


def link_to(my_rel, target_zim_path, frag=''):
    t_rel = safe(rel_of(target_zim_path))
    if t_rel is None:
        return None
    mine = posixpath.dirname(my_rel)
    out = posixpath.relpath(t_rel, mine) if mine else t_rel
    return '/'.join(urllib.parse.quote(s) for s in out.split('/')) + frag


seeds = [MAIN]
if os.path.exists(SEED_FILE):
    seeds += ['A/' + t.strip() for t in open(SEED_FILE, encoding='utf-8') if t.strip()]

seeds = [s for s in dict.fromkeys(seeds) if entry(s)]
# Process real pages before redirects so a redirect stub can never steal a real
# article's case-folded filename on Windows/macOS.
queue = [s for s in seeds if not entry(s).is_redirect] + [s for s in seeds if entry(s).is_redirect]
visited, articles, redirects, ci_skipped, assets, unresolved = set(), 0, 0, 0, set(), []

while queue:
    path = queue.pop(0)
    if path in visited:
        continue
    visited.add(path)
    e = entry(path)
    if e is None:
        continue

    if e.is_redirect:
        tgt = e.get_redirect_entry().path
        tgt = tgt if tgt.startswith('A/') else 'A/' + tgt
        if tgt not in visited:
            queue.append(tgt)
        my_rel = safe(rel_of(path))
        if my_rel is None:
            ci_skipped += 1
            continue
        dest = os.path.join(DEST, my_rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        r = link_to(my_rel, tgt)
        if r:
            open(dest, 'w', encoding='utf-8').write(
                '<!DOCTYPE html><html lang="zh"><head><meta charset="utf-8">'
                f'<meta http-equiv="refresh" content="0; url={r}">'
                f'<link rel="canonical" href="{r}"><title>跳转</title></head>'
                f'<body><a href="{r}">此条目已重定向，点此继续。</a></body></html>')
            redirects += 1
            articles += 1
        continue

    my_rel = safe(rel_of(path))
    if my_rel is None:
        continue
    dest = os.path.join(DEST, my_rel)
    os.makedirs(os.path.dirname(dest), exist_ok=True)

    item = e.get_item()
    data = bytes(item.content)
    if not path.startswith('A/') or ASSET.search(path):
        open(dest, 'wb').write(data)
        assets.add(path)
        continue

    html = data.decode('utf-8', 'replace')
    # MediaWiki's startup.js keeps requesting modules at runtime; a static mirror
    # has no ResourceLoader to serve them, so drop script tags and stay CSS-only.
    html = re.sub(r'<script\b[^>]*>[\s\S]*?</script>', '', html, flags=re.I)
    html = re.sub(r'\son\w+="[^"]*"', '', html, flags=re.I)

    def fix(mo):
        pre, ref, post = mo.groups()
        frag = '#' + ref.split('#', 1)[1] if '#' in ref else ''
        if ref.startswith(SELF):
            target = from_self(ref)
        elif ref.startswith(('http://', 'https://', '//', 'data:', 'mailto:', '#', 'javascript:')):
            return pre + ref + post
        else:
            target = resolve(path, ref)
            if entry(target) is None:
                unresolved.append((path, ref))
                return pre + ref + post
        if target is None:
            unresolved.append((path, ref))
            return pre + ref + post
        if target not in visited:
            queue.append(target)
        te = entry(target)
        if te.is_redirect:
            t2 = te.get_redirect_entry().path
            t2 = t2 if t2.startswith('A/') else 'A/' + t2
            target = t2
        new = link_to(my_rel, target, frag)
        return pre + (new or ref) + post

    open(dest, 'w', encoding='utf-8').write(ATTR.sub(fix, html))
    articles += 1

asset_files = 0
for a in sorted(assets):
    e = entry(a)
    if e is None or e.is_redirect:
        continue
    r = safe(rel_of(a))
    if r is None:
        continue
    d = os.path.join(DEST, r)
    if os.path.exists(d):
        asset_files += 1
        continue
    os.makedirs(os.path.dirname(d), exist_ok=True)
    open(d, 'wb').write(bytes(e.get_item().content))
    asset_files += 1

# CSS reaches assets through url(), which the href/src sweep above never sees.
CSS_URL = re.compile(r'url\(\s*(["\']?)([^\'")]+)\1\s*\)')
css_fixed = 0
for base, _, fs in os.walk(DEST):
    for fn in fs:
        if not fn.endswith('.css'):
            continue
        p = os.path.join(base, fn)
        rel_css = os.path.relpath(p, DEST).replace('\\', '/')
        text = open(p, encoding='utf-8', errors='replace').read()

        def fix_css(mo):
            global css_fixed
            q, u = mo.group(1), mo.group(2)
            if u.startswith(('data:', 'http://', 'https://', '//')):
                if u.startswith(SELF):
                    tgt = from_self(u)
                    if tgt is None:
                        return mo.group(0)
                else:
                    return mo.group(0)
            else:
                clean = urllib.parse.unquote(u.split('#')[0].split('?')[0])
                base_zim = 'A/' + posixpath.dirname(urllib.parse.unquote(rel_css))
                tgt = posixpath.normpath(posixpath.join(base_zim, clean)) if not clean.startswith('/') \
                    else clean.lstrip('/')
                if not tgt.startswith('A/'):
                    tgt = 'A/' + tgt
                if entry(tgt) is None:
                    return mo.group(0)
            e = entry(tgt)
            if e is None or e.is_redirect:
                return mo.group(0)
            r = safe(rel_of(tgt))
            if r is None:
                return mo.group(0)
            d = os.path.join(DEST, r)
            if not os.path.exists(d):
                os.makedirs(os.path.dirname(d), exist_ok=True)
                open(d, 'wb').write(bytes(e.get_item().content))
                assets.add(tgt)
            mine = posixpath.dirname(rel_css)
            new = '/'.join(urllib.parse.quote(s) for s in
                           (posixpath.relpath(r, mine) if mine else r).split('/'))
            css_fixed += 1
            return f'url({q}{new}{q})'

        open(p, 'w', encoding='utf-8').write(CSS_URL.sub(fix_css, text))

# GitHub Pages needs a landing file at the root
main_rel = safe(rel_of(MAIN))
if main_rel and os.path.exists(os.path.join(DEST, main_rel)):
    import shutil
    shutil.copyfile(os.path.join(DEST, main_rel), os.path.join(DEST, 'index.html'))

size = sum(os.path.getsize(os.path.join(x, f)) for x, _, fs in os.walk(DEST) for f in fs)
htmls = sum(1 for x, _, fs in os.walk(DEST) for f in fs if f.endswith('.html'))
print(f'entries visited : {len(visited)}')
print(f'html files      : {htmls}  (redirects: {redirects}, case-dedup skipped: {ci_skipped})')
print(f'asset files     : {asset_files}')
print(f'css url() fixed : {css_fixed}')
print(f'unresolved refs : {len(unresolved)}')
for u in unresolved[:12]:
    print('   ?', u[0][:28], '->', u[1][:64])
print(f'total           : {size/1048576:.2f} MiB')
