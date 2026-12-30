#!/usr/bin/env python3
"""Publish one archive snapshot as a GitHub Release with its large assets.

Used instead of committing the ZIM and the source dump into git history, where each
snapshot would permanently add ~8.5 MB of blobs. Re-running for the same tag updates
that release in place, and only the newest releases are kept.
"""
import json
import os
import sys
import urllib.error
import urllib.request

API = 'https://api.github.com'
KEEP = int(os.environ.get('RELEASE_KEEP', '12'))

repo, token_file, tag, name, body = sys.argv[1:6]
assets = sys.argv[6:]
token = open(token_file, encoding='utf-8').read().strip()


def call(method, path, *, payload=None, upload=None, query=''):
    headers = {
        'Authorization': 'Bearer ' + token,
        'Accept': 'application/vnd.github+json',
        'User-Agent': 'pluralitycn-archive-sync',
        'X-GitHub-Api-Version': '2022-11-28',
    }
    data = None
    if payload is not None:
        data = json.dumps(payload).encode()
        headers['Content-Type'] = 'application/json'
    elif upload is not None:
        data = open(upload, 'rb').read()
        headers['Content-Type'] = 'application/octet-stream'
        headers['Content-Length'] = str(len(data))
    req = urllib.request.Request(
        (path if path.startswith('http') else API + path) + query,
        data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            raw = r.read()
        return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        detail = e.read().decode('utf-8', 'replace')[:300]
        raise SystemExit(f'GitHub API {method} {path} -> {e.code}: {detail}')


rel = {}
try:
    rel = call('GET', f'/repos/{repo}/releases/tags/{tag}')
except SystemExit:
    pass
if not rel:
    rel = call('POST', f'/repos/{repo}/releases',
               payload={'tag_name': tag, 'name': name, 'body': body,
                        'target_commitish': 'main', 'prerelease': False})
    print(f'created release {rel["id"]} for {tag}')
else:
    call('PATCH', f'/repos/{repo}/releases/{rel["id"]}', payload={'name': name, 'body': body})
    print(f'reusing release {rel["id"]} for {tag}')

upload_base = rel['upload_url'].split('{')[0]
for path in assets:
    fname = os.path.basename(path)
    for existing in rel.get('assets', []):
        if existing['name'] == fname:
            call('DELETE', existing['url'])
    size = os.path.getsize(path)
    out = call('POST', upload_base, upload=path, query=f'?name={fname}')
    print(f'uploaded {fname} ({size/1048576:.2f} MiB, {out.get("state")}): {out.get("browser_download_url")}')

allrels = call('GET', f'/repos/{repo}/releases', query='?per_page=100')
prunable = [r for r in allrels if r.get('tag_name', '').startswith('snapshot-')
            and not r.get('draft') and not r.get('prerelease')]
prunable.sort(key=lambda r: r.get('published_at') or '', reverse=True)
for stale in prunable[KEEP:]:
    call('DELETE', f'/repos/{repo}/releases/{stale["id"]}')
    print(f'pruned release {stale["tag_name"]} (kept newest {KEEP})')
print('RELEASE OK')
