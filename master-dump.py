#!/usr/bin/env python3
"""Build a rebuildable archival master for wiki.pluralitycn.com:
full revision history as MediaWiki dump XML + every uploaded file + siteinfo.

All traffic goes through the local pacing proxy (pacer.py), which is reached by
pointing the hostname at 172.17.0.1 with a TLS server-name override.
"""
import http.client, json, os, socket, ssl, sys, time, urllib.parse
from xml.sax.saxutils import escape

PACER_IP, PACER_PORT = '172.17.0.1', 443
SNI = 'wiki.pluralitycn.com'
OUT = '/srv/pluralitycn-archive/master'
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/155.0.0.0 Safari/537.36')
os.makedirs(OUT, exist_ok=True)
os.makedirs(os.path.join(OUT, 'images'), exist_ok=True)

# The pacer serves a self-signed cert we generated; trust that file only and keep
# full certificate + hostname verification by overriding only the TCP address.
CTX = ssl.create_default_context(cafile='/srv/pluralitycn-archive/pacer.crt')


class PacedConnection(http.client.HTTPSConnection):
    def connect(self):
        sock = socket.create_connection((PACER_IP, self.port), self.timeout)
        self.sock = CTX.wrap_socket(sock, server_hostname=SNI)


def request(path, binary=False):
    """One paced request through the proxy; retries until the pacer resolves it."""
    for attempt in range(30):
        try:
            c = PacedConnection(SNI, PACER_PORT, timeout=180, context=CTX)
            c.request('GET', path, headers={'user-agent': UA, 'host': SNI,
                                            'accept-encoding': 'identity'})
            r = c.getresponse()
            data = r.read()
            c.close()
            if r.status in (429, 502, 503):
                time.sleep(20)
                continue
            if not binary and data[:200].lstrip().startswith(b'<script'):
                time.sleep(30)          # pacer should have eaten these
                continue
            return r.status, data
        except Exception as e:
            sys.stderr.write(f'retry {attempt}: {e}\n')
            time.sleep(10)
    raise RuntimeError('gave up on ' + path[:120])


def api(**q):
    q = dict(q)
    q.setdefault('action', 'query')
    q.update({'format': 'json', 'formatversion': '2'})
    path = '/api.php?' + urllib.parse.urlencode(q)
    last = b''
    for _ in range(6):
        st, data = request(path)
        last = data[:160]
        try:
            d = json.loads(data)
            if 'query' in d:
                return d['query']
        except json.JSONDecodeError:
            pass
        time.sleep(15)
    raise RuntimeError(f'non-json for {path[:120]} (status {st}): {last!r}')


def all_pages():
    # This API build rejects apnamespace=all, so walk real namespace ids from siteinfo.
    si = api(**{'meta': 'siteinfo', 'siprop': 'namespaces'})
    ids = sorted(int(k) for k in si['namespaces'] if int(k) >= 0)
    pages = []
    for ns in ids:
        cont = {}
        while True:
            q = {'action': 'query', 'list': 'allpages', 'apnamespace': ns, 'aplimit': '500'}
            q.update(cont)
            d = api(**q)
            pages += d['allpages']
            if 'continue' not in d:
                break
            cont = d['continue']
    return pages


print('[1/4] page inventory', flush=True)
pages = all_pages()
print(f'      pages: {len(pages)}', flush=True)

print('[2/4] revisions (full history)', flush=True)
revisions = {}
done = 0
for p in pages:
    title = p['title']
    revs, cont = [], {}
    while True:
        q = {'action': 'query', 'prop': 'revisions', 'titles': title,
             'rvlimit': '500', 'rvdir': 'newer',
             'rvprop': 'ids|timestamp|user|comment|sha1|content|size',
             'rvslots': 'main'}
        q.update(cont)
        try:
            d = api(**q)
        except Exception as e:
            print(f'      ! {title}: {e}', flush=True)
            break
        for pg in d['pages']:
            for rv in pg.get('revisions', []):
                revs.append(rv)
        if 'continue' not in d:
            break
        cont = d['continue']
    revisions[title] = revs
    done += 1
    if done % 25 == 0:
        print(f'      {done}/{len(pages)} pages, {sum(len(v) for v in revisions.values())} revisions', flush=True)

total_rev = sum(len(v) for v in revisions.values())
print(f'      collected {total_rev} revisions', flush=True)

print('[3/4] uploaded files', flush=True)
imgs, cont = [], {}
while True:
    q = {'action': 'query', 'list': 'allimages', 'ailimit': '500', 'aiprop': 'url|size|mime|timestamp'}
    q.update(cont)
    d = api(**q)
    imgs += d['allimages']
    if 'continue' not in d:
        break
    cont = d['continue']
for i in imgs:
    path = urllib.parse.urlparse(i['url']).path
    name = os.path.basename(path)
    st, data = request(path, binary=True)
    if st == 200:
        open(os.path.join(OUT, 'images', name), 'wb').write(data)
    else:
        print(f'      ! {name} -> {st}', flush=True)
print(f'      images: {len(os.listdir(os.path.join(OUT, "images")))}', flush=True)

print('[4/4] writing dump + metadata', flush=True)
si = api(**{'meta': 'siteinfo', 'siprop': 'general|namespaces|namespacealiases|statistics'})
json.dump(si, open(os.path.join(OUT, 'siteinfo.json'), 'w', encoding='utf-8'), ensure_ascii=False)

with open(os.path.join(OUT, 'current.xml'), 'w', encoding='utf-8') as f:
    g = si['general']
    f.write('<?xml version="1.0" encoding="UTF-8"?>\n')
    f.write('<mediawiki xmlns="http://www.mediawiki.org/xml/export-0.11/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
            'xsi:schemaLocation="http://www.mediawiki.org/xml/export-0.11/ '
            'http://www.mediawiki.org/xml/export-0.11.xsd" version="0.11" xml:lang="zh-cn">\n')
    f.write(f'  <siteinfo><sitename>{escape(g["sitename"])}</sitename>'
            f'<base>{escape(g.get("base", g["server"]))}</base>'
            f'<generator>MediaWiki {g.get("generator","")}</generator>'
            f'<case>{escape(g.get("case","first-letter"))}</case></siteinfo>\n')
    n = 0
    for title, revs in revisions.items():
        if not revs:
            continue
        f.write('  <page>\n')
        f.write(f'    <title>{escape(title)}</title>\n')
        for rv in revs:
            f.write('    <revision>\n')
            f.write(f'      <id>{rv.get("revid", 0)}</id>\n')
            f.write(f'      <timestamp>{rv.get("timestamp", "1970-01-01T00:00:00Z")}</timestamp>\n')
            if rv.get('user'):
                f.write(f'      <contributor><username>{escape(rv["user"])}</username></contributor>\n')
            if rv.get('comment'):
                f.write(f'      <comment>{escape(rv["comment"])}</comment>\n')
            if rv.get('sha1'):
                f.write(f'      <sha1>{rv["sha1"]}</sha1>\n')
            slot = (rv.get('slots') or {}).get('main') or {}
            model = slot.get('contentmodel') or rv.get('contentmodel') or 'wikitext'
            fmt = slot.get('format') or 'text/x-wiki'
            content = slot.get('content') or rv.get('content') or ''
            f.write(f'      <text xml:space="preserve" xml:lang="zh-cn" '
                    f'raw_sha1="{rv.get("sha1","")}" bytes="{rv.get("size",0)}" '
                    f'contentmodel="{model}" format="{fmt}">{escape(content)}</text>\n')
            f.write('    </revision>\n')
        f.write('  </page>\n')
        n += 1
    f.write('</mediawiki>\n')
print(f'      pages written to dump: {n}', flush=True)

# Remove legacy duplicate compressed dump if left over from an earlier run;
# sync.sh packages this directory into pluralitycn-source-dump.tar.gz.
legacy_gz = os.path.join(OUT, 'current.xml.gz')
if os.path.exists(legacy_gz):
    os.remove(legacy_gz)

json.dump({'captured_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
           'pages': len(pages), 'revisions': total_rev, 'images': len(imgs),
           'statistics': si.get('statistics')},
          open(os.path.join(OUT, 'manifest.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
print('DONE', flush=True)
