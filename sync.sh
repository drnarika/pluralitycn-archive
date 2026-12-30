#!/usr/bin/env bash
# Periodic sync of the wiki.pluralitycn.com archive: scrape -> build -> validate -> push.
# Skips work when upstream has not changed, and never publishes an unvalidated build.
set -uo pipefail

BASE=/srv/pluralitycn-archive
BIN=$BASE/bin
OUT=$BASE/out
TMP=$BASE/tmp
WORK=$BASE/mirror-new
REPO=$BASE/site-repo
REPO_SLUG=drnarika/pluralitycn-archive
REPO_HTTP=https://github.com/$REPO_SLUG
TOKEN_FILE=$BASE/github_token
MASTER=$BASE/master
STATE=$BASE/state.json
STATUS_FILE=$BASE/last-check.json
WEBHOOK_FILE=$BASE/notify_webhook
SNAPS=$BASE/snapshots
SNAP_DAYS=${SNAP_DAYS:-14}
IMG=ghcr.nju.edu.cn/openzim/mwoffliner:latest
ZIMTOOLS=ghcr.nju.edu.cn/openzim/zim-tools:latest
API=https://wiki.pluralitycn.com/api.php
UA='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/155.0.0.0 Safari/537.36'
export PACER_RATE=${PACER_RATE:-1.2}
CURRENT_SIG=""

log() { printf '[%s] %s\n' "$(date -u +%H:%M:%S)" "$*"; }

record_status() {
  local st=$1 msg=$2
  python3 - "$STATUS_FILE" "$st" "$CURRENT_SIG" "$msg" <<'PY' 2>/dev/null || true
import json, os, sys, time
path, st, sig, msg = sys.argv[1:5]
prev = {}
if os.path.exists(path):
    try:
        prev = json.load(open(path, encoding='utf-8'))
    except Exception:
        prev = {}
now = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
is_ok = st.startswith('ok')
fails = 0 if is_ok else int(prev.get('consecutive_failures', 0)) + 1
out = {
    'last_check_utc': now,
    'status': st,
    'sig': sig or prev.get('sig', ''),
    'message': msg,
    'consecutive_failures': fails,
    'last_success_utc': now if is_ok else prev.get('last_success_utc', ''),
}
open(path, 'w', encoding='utf-8').write(json.dumps(out, ensure_ascii=False, indent=2) + '\n')
PY
}

notify_failure() {
  local msg=$1
  local url=${NOTIFY_WEBHOOK:-}
  [ -z "$url" ] && [ -s "$WEBHOOK_FILE" ] && url=$(tr -d '\r\n' < "$WEBHOOK_FILE")
  [ -n "$url" ] || return 0
  python3 - "$url" "$msg" "$CURRENT_SIG" <<'PY' 2>/dev/null || true
import json, socket, sys, time, urllib.request
url, msg, sig = sys.argv[1:4]
payload = json.dumps({
    'service': 'pluralitycn-sync',
    'host': socket.gethostname(),
    'time_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
    'sig': sig,
    'error': msg,
    'text': f'[pluralitycn-sync] FAILED on {socket.gethostname()} (sig={sig}): {msg}',
}, ensure_ascii=False).encode('utf-8')
req = urllib.request.Request(url, data=payload, headers={'Content-Type': 'application/json', 'User-Agent': 'pluralitycn-sync'})
urllib.request.urlopen(req, timeout=15).read()
PY
}

fail() {
  record_status 'failed' "$*"
  notify_failure "$*"
  printf 'SYNC ABORT: %s\n' "$*" >&2
  exit 1
}

mkdir -p "$OUT" "$TMP" "$SNAPS"
cd "$BASE" || fail 'base dir missing'
[ -d "$REPO/.git" ] || fail "repo clone missing at $REPO"

# ---- 1. has upstream changed? ---------------------------------------------
live=$(curl -sS -m 60 -A "$UA" "$API?action=query&meta=siteinfo&siprop=general|statistics&format=json&formatversion=2") \
  || fail 'upstream unreachable; keeping the last published snapshot'

eval "$(printf '%s' "$live" | python3 -c '
import json, sys
d = json.load(sys.stdin)["query"]
g, s = d["general"], d["statistics"]
print("edits=%s pages=%s articles=%s generator=%r" % (s["edits"], s["pages"], s["articles"], g["generator"]))
')" || fail 'cannot parse upstream statistics'
sig="${edits}:${pages}"
CURRENT_SIG="$sig"

if [ -f "$STATE" ] && [ "$(python3 -c "import json;print(json.load(open('$STATE'))['sig'])" 2>/dev/null)" = "$sig" ]; then
  log "upstream unchanged (edits=$edits pages=$pages); nothing to do"
  record_status 'ok-unchanged' "upstream unchanged (edits=$edits pages=$pages)"
  exit 0
fi
log "upstream changed: sig=$sig"

# ---- 2. pacing proxy -------------------------------------------------------
# The container maps the real hostname to this proxy, so it has to own port 443.
# Purge the proxy cache first: page URLs do not change when a page is edited, so a
# warm cache would silently republish yesterday's content.
export PACER_PORT=443
rm -rf "${PACER_CACHE:-$BASE/cache}"
ss -ltn | grep -q '172.17.0.1:443 ' && fail 'port 443 on docker0 is already taken'
python3 "$BIN/pacer.py" >/tmp/pluralitycn-pacer.log 2>&1 &
PACER=$!
trap 'kill "$PACER" 2>/dev/null || true' EXIT
for _ in $(seq 1 15); do
  curl -sSk -m 5 -o /dev/null "https://172.17.0.1/__stats" && break
  sleep 1
done
curl -sSk -m 5 -o /dev/null "https://172.17.0.1/__stats" || fail 'pacer did not come up'
log 'pacer up on 172.17.0.1:443'
RES=(-sS --cacert "$BASE/pacer.crt" --resolve wiki.pluralitycn.com:443:172.17.0.1)

# ---- 3. ZIM ----------------------------------------------------------------
rm -f "$OUT"/*.zim
curl "${RES[@]}" -o "$TMP/wiki1.png" "https://wiki.pluralitycn.com/icons/wiki1.png" || fail 'favicon fetch failed'
docker run --rm --add-host wiki.pluralitycn.com:172.17.0.1 \
  -v "$OUT":/output -v "$TMP":/tmpmwo "$IMG" mwoffliner \
  --mwUrl=https://wiki.pluralitycn.com --mwActionApiPath=/api.php --insecure \
  --adminEmail=archive@pluralitycn.com --outputDirectory=/output --osTmpDir=/tmpmwo \
  --customZimFavicon=/tmpmwo/wiki1.png --addNamespaces=4,12 --getCategories \
  --requestTimeout=600 --speed=1 --logLevel=info \
  --customZimTitle='多意识体中文百科 离线存档' \
  --customZimDescription="wiki.pluralitycn.com 全站快照（${generator}）" \
  --customZimName=pluralitycn-wiki >"$BASE/scrape.log" 2>&1 \
  || { tail -20 "$BASE/scrape.log"; fail 'mwoffliner run failed'; }

zim=$(ls "$OUT"/pluralitycn-wiki*.zim 2>/dev/null | head -1)
[ -n "$zim" ] || fail 'no zim produced'
docker run --rm -v "$OUT":/z --entrypoint "" "$ZIMTOOLS" zimcheck -A "/z/$(basename "$zim")" 2>&1 \
  | grep -q 'Overall Test Status: Pass' || fail 'zimcheck failed'
log "zim ok: $(basename "$zim") $(( $(stat -c%s "$zim") / 1024 )) KiB"

# ---- 4. seed title list (paginated across namespaces) ----------------------
python3 - "$BASE/pacer.crt" "$BASE/titles.txt" "$UA" <<'PY' || fail 'title list fetch failed'
import http.client, json, socket, ssl, sys, time, urllib.parse

cafile, out_path, ua = sys.argv[1:4]
ctx = ssl.create_default_context(cafile=cafile)

class PacedConnection(http.client.HTTPSConnection):
    def connect(self):
        sock = socket.create_connection(('172.17.0.1', self.port), self.timeout)
        self.sock = ctx.wrap_socket(sock, server_hostname='wiki.pluralitycn.com')

def get_json(q):
    path = '/api.php?' + urllib.parse.urlencode(q)
    for _ in range(10):
        try:
            c = PacedConnection('wiki.pluralitycn.com', 443, timeout=120, context=ctx)
            c.request('GET', path, headers={
                'user-agent': ua,
                'host': 'wiki.pluralitycn.com',
                'accept-encoding': 'identity',
            })
            r = c.getresponse()
            data = r.read()
            c.close()
            if r.status == 200:
                d = json.loads(data)
                if 'query' in d:
                    return d
        except Exception:
            pass
        time.sleep(10)
    raise SystemExit('failed to fetch ' + path[:120])

titles = []
for ns in (0, 4, 12, 14):
    cont = {}
    while True:
        q = {'action': 'query', 'list': 'allpages', 'apnamespace': ns,
             'aplimit': '500', 'format': 'json', 'formatversion': '2'}
        q.update(cont)
        d = get_json(q)
        titles.extend(p['title'] for p in d['query']['allpages'])
        if 'continue' not in d:
            break
        cont = d['continue']
open(out_path, 'w', encoding='utf-8').write('\n'.join(titles) + '\n')
PY
log "seed titles: $(wc -l <"$BASE/titles.txt")"

# ---- 5. rebuildable source dump -------------------------------------------
rm -rf "$MASTER/images"
python3 "$BIN/master-dump.py" >"$BASE/master-dump.log" 2>&1 \
  || { [ -s "$MASTER/current.xml" ] || fail 'source dump failed and no previous dump exists'
       log 'WARNING: dump failed, publishing with the previous master'; }

# ---- 6. static site --------------------------------------------------------
rm -rf "$WORK"
python3 "$BIN/make-mirror.py" "$WORK" >/dev/null 2>&1 || fail 'mirror extraction failed'
cp "$BIN/search.html" "$WORK/search.html"
python3 "$BIN/add-search.py" "$WORK" >/dev/null || fail 'search index build failed'
python3 "$BIN/apply-style.py" "$WORK" >/dev/null || fail 'style pass failed'

python3 - "$WORK" "$MASTER/manifest.json" "$zim" "$pages" "$generator" "$REPO_HTTP" "$sig" \
  >"$BASE/build-stats.json" <<'PY'
import glob, json, os, sys, time
work, manifest, zim, pages, gen, repo_http, sig = sys.argv[1:8]
htmls = glob.glob(os.path.join(work, '**', '*.html'), recursive=True)
chrome = {'index.html', 'search.html', 'README.html'}
stubs = sum(1 for f in htmls if 'http-equiv="refresh"' in open(f, encoding='utf-8', errors='replace').read())
real = [f for f in htmls if os.path.basename(f) not in chrome
        and 'http-equiv="refresh"' not in open(f, encoding='utf-8', errors='replace').read()]
assets = sum(
    1 for f in glob.glob(os.path.join(work, '**', '*'), recursive=True)
    if os.path.isfile(f)
    and not f.endswith(('.html', '.md', '.json'))
    and os.path.basename(f) != '.nojekyll'
)
m = json.load(open(manifest, encoding='utf-8')) if os.path.exists(manifest) else {}
print(json.dumps({
    'captured': time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime()),
    'sig': sig,
    'generator': gen,
    'articles': len(real),
    'stubs': stubs,
    'assets': assets,
    'live_pages': int(pages),
    'zim_kib': round(os.path.getsize(zim) / 1024),
    'dump_pages': m.get('pages', 'n/a'),
    'dump_revisions': m.get('revisions', 'n/a'),
    'release_base': repo_http.rstrip('/') + '/releases',
}))
PY
[ -s "$BASE/build-stats.json" ] || fail 'build stats not written'
python3 "$BIN/render-readme.py" "$WORK" "$BASE/build-stats.json" >/dev/null || fail 'readme render failed'

report=$(python3 "$BIN/check-mirror.py" "$WORK") || { printf '%s\n' "$report" | tail -20; fail 'mirror link check failed; refusing to push'; }
printf '%s\n' "$report" | grep -E 'html files|relative refs|case collisions|css url'

read -r counted revs <<EOF
$(python3 -c "import json;d=json.load(open('$BASE/build-stats.json'));print(d['articles'], d['dump_revisions'])")
EOF
ratio=$(python3 -c "print(round($counted/max($articles,1),3))")
[ "$(python3 -c "print(1 if $ratio >= 0.9 else 0)")" = "1" ] || fail "coverage $ratio below 0.9 of live articles"
log "site built: $counted articles (coverage $ratio), 0 broken refs"

# ---- 7. publish ------------------------------------------------------------
find "$REPO" -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +
touch "$REPO/.nojekyll"          # without it Pages runs Jekyll and drops _mw_/_res_/_assets_
cp -a "$WORK/." "$REPO/"
# Large originals go to Releases, not into git history (~8.5 MB of permanent blobs
# per snapshot otherwise).
ASSETS=$BASE/assets
rm -rf "$ASSETS"; mkdir -p "$ASSETS"
cp "$zim" "$ASSETS/pluralitycn-wiki.zim"
tar --exclude='./current.xml.gz' -czf "$ASSETS/pluralitycn-source-dump.tar.gz" -C "$MASTER" .
cp "$BASE/build-stats.json" "$ASSETS/CAPTURED.json"
( cd "$ASSETS" && sha256sum pluralitycn-wiki.zim pluralitycn-source-dump.tar.gz >SHA256SUMS.txt )

cd "$REPO" || fail 'repo dir missing'
git add -A
# README.html and README.md carry the capture timestamp and would otherwise commit every run.
churn=$(git diff --cached --name-only | grep -vE '^README\.(html|md)$' | head -1)
SSH='ssh -i /root/.ssh/id_ed25519 -p 443 -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new'
tag="snapshot-$(date -u +%Y%m%dT%H%M%SZ)"
sync_outcome='ok-synced'
if [ -z "$churn" ]; then
  log 'rendered content identical; skipping main commit and publishing source release on HEAD'
  git reset -q HEAD -- .
  git checkout -q -- .
  git clean -fdq
  sync_outcome='ok-release-only'
else
  git commit -q -m "Automated snapshot ${sig}: $counted articles in the rendered mirror" \
    || fail 'git commit failed'
  GIT_SSH_COMMAND="$SSH" git push -q origin main || fail 'git push failed; last good snapshot stays published'
  git gc --auto -q 2>/dev/null || true
fi
git tag -f -a "$tag" -m "wiki.pluralitycn.com snapshot at $(date -u +%FT%TZ): $counted rendered articles, $revs revisions in the source dump" \
  || fail 'git tag failed'
GIT_SSH_COMMAND="$SSH" git push -q -f origin "refs/tags/$tag" || fail "tag $tag not pushed"
log "tagged $tag ($sync_outcome)"
if [ -f "$TOKEN_FILE" ]; then
  python3 "$BIN/publish-release.py" "$REPO_SLUG" "$TOKEN_FILE" "$tag" \
    "Snapshot ${tag#snapshot-}" \
    "Rendered mirror: $counted articles ($revs revisions in the source dump). Capture $sig of the upstream wiki." \
    "$ASSETS/pluralitycn-wiki.zim" "$ASSETS/pluralitycn-source-dump.tar.gz" \
    "$ASSETS/SHA256SUMS.txt" "$ASSETS/CAPTURED.json" \
    || log "WARNING: release upload failed; assets still staged at $ASSETS and tag $tag pushed"
else
  log "no release token at $TOKEN_FILE; assets left at $ASSETS (tag $tag already pushed)"
fi

# ---- 8. retention ----------------------------------------------------------
snap="$SNAPS/$(date -u +%Y%m%dT%H%M%SZ)-e${edits}"
mkdir -p "$snap"
cp "$zim" "$snap/"
cp -a "$MASTER" "$snap/master"
find "$SNAPS" -mindepth 1 -maxdepth 1 -type d -mtime +"$SNAP_DAYS" -exec rm -rf {} + 2>/dev/null
printf '{"sig":"%s","captured":"%s","articles":%s}\n' "$sig" "$(date -u +%FT%TZ)" "$counted" >"$STATE"
record_status "$sync_outcome" "articles=$counted revisions=$revs tag=$tag"
log "snapshot kept at $snap (retention ${SNAP_DAYS}d)"
log "upstream traffic this run: $(curl -sSk -m 5 https://172.17.0.1/__stats 2>/dev/null || echo '(pacer already stopped)')"
log 'SYNC COMPLETE'
