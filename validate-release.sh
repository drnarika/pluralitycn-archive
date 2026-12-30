#!/usr/bin/env bash
set -uo pipefail
BASE=/srv/pluralitycn-archive
VENV=$BASE/venv/bin/python3
S=$BASE/staging

echo '=== 1. syntax ==='
bash -n "$S/sync.sh" && echo 'sync.sh OK'
for f in render-readme.py publish-release.py; do $VENV -c "import ast,sys;ast.parse(open(sys.argv[1]).read())" "$S/$f" && echo "$f OK"; done

echo '=== 2. README renders release links from real build stats ==='
rm -rf /tmp/readmetest && cp -a "$BASE/mirror-new" /tmp/readmetest
$VENV -c "
import json
d = json.load(open('$BASE/build-stats.json'))
d['release_base'] = 'https://github.com/drnarika/pluralitycn-archive/releases'
json.dump(d, open('$BASE/build-stats-test.json','w'))
print('stats:', {k: d[k] for k in ('articles','stubs','dump_revisions','zim_kib')})
"
$VENV "$S/render-readme.py" /tmp/readmetest "$BASE/build-stats-test.json"
grep -oE 'href="[^"]*releases[^"]*"' /tmp/readmetest/README.html | sort -u
echo "--- still any repo-local archive reference? ---"
grep -c 'archive/pluralitycn' /tmp/readmetest/README.html || echo '0 (good)'

echo '=== 3. commit/tag/push mechanics against a throwaway remote ==='
rm -rf /tmp/fake.git /tmp/fakerepo
git init -q --bare /tmp/fake.git
git clone -q "$BASE/site-repo" /tmp/fakerepo
cd /tmp/fakerepo || exit 1
git remote set-url origin /tmp/fake.git
# simulate a rendered-content change
printf '<p>probe</p>\n' >> Blackout.html
git add -A
churn=$(git diff --cached --name-only | grep -vE '^README\.(html|md)$' | head -1)
echo "churn with page change = [$churn]"
git commit -q -m "Automated snapshot test: 192 articles in the rendered mirror"
git tag -f -a snapshot-test -m 'test tag'
git push -q origin main && git push -q -f origin refs/tags/snapshot-test && echo 'pushed branch + tag to throwaway remote'
git ls-remote /tmp/fake.git | sed 's/^[0-9a-f]*\t/  ref: /'

echo '=== 4. churn filter must ignore a README-only timestamp change ==='
sed -i 's/离线存档/离线存档Y/' README.html
[ -f README.md ] && sed -i 's/离线快照/离线快照Y/' README.md
git add -A
echo "churn readme-only = [$(git diff --cached --name-only | grep -vE '^README\.(html|md)$' | head -1)]"
echo '=== 5. release helper without a token fails clearly, not silently ==='
$VENV "$S/publish-release.py" drnarika/pluralitycn-archive /nonexistent/token t n b "$BASE/out" 2>&1 | tail -2
