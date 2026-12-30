#!/usr/bin/env bash
# First release for the repo, pointing at the already-published commit, so the
# README download links resolve before the archive/ files leave the git tree.
set -uo pipefail
BASE=/srv/pluralitycn-archive
PY=$BASE/venv/bin/python3
ASSETS=$BASE/assets
STATS=$BASE/build-stats.json

head -1 "$BASE/scrape.log" >/dev/null 2>&1
tag="snapshot-$(date -u +%Y%m%dT%H%M%SZ)"

mkdir -p "$ASSETS"
zim=$(ls "$BASE"/out/pluralitycn-wiki*.zim | head -1)
[ -n "$zim" ] || { echo 'no zim on disk'; exit 1; }
cp "$zim" "$ASSETS/pluralitycn-wiki.zim"
tar --exclude='./current.xml.gz' -czf "$ASSETS/pluralitycn-source-dump.tar.gz" -C "$BASE/master" .
$PY -c "
import json
d = json.load(open('$STATS'))
d['release_base'] = 'https://github.com/drnarika/pluralitycn-archive/releases'
json.dump(d, open('$ASSETS/CAPTURED.json', 'w'))
print('stats', {k: d[k] for k in ('captured','articles','stubs','dump_revisions','zim_kib')})
"
( cd "$ASSETS" && sha256sum pluralitycn-wiki.zim pluralitycn-source-dump.tar.gz >SHA256SUMS.txt )

cd "$BASE/site-repo" || exit 1
git tag -a "$tag" -m "wiki.pluralitycn.com snapshot ${tag#snapshot-}: $(python3 -c "import json;print(json.load(open('$ASSETS/CAPTURED.json'))['articles'])") rendered articles"
GIT_SSH_COMMAND='ssh -i /root/.ssh/id_ed25519 -p 443 -o IdentitiesOnly=yes' git push -q origin "refs/tags/$tag" && echo "tagged+pushed $tag at $(git rev-parse --short HEAD)"

$PY "$BASE/bin/publish-release.py" drnarika/pluralitycn-archive "$BASE/github_token" "$tag" \
  "Snapshot ${tag#snapshot-}" \
  "首个正式 Release，指向当前已发布的站点提交。渲染条目 $(python3 -c "import json;print(json.load(open('$ASSETS/CAPTURED.json'))['articles'])") 篇；源码包含完整编辑历史。" \
  "$ASSETS/pluralitycn-wiki.zim" "$ASSETS/pluralitycn-source-dump.tar.gz" \
  "$ASSETS/SHA256SUMS.txt" "$ASSETS/CAPTURED.json"
