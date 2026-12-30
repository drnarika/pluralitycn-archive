#!/usr/bin/env bash
# Validate the two publish-gate fixes without re-scraping.
set -uo pipefail
BASE=/srv/pluralitycn-archive
REPO=$BASE/site-repo
WORK=$BASE/mirror-new

install -m 0755 "$BASE/staging/sync.sh" "$BASE/bin/sync.sh"
bash -n "$BASE/bin/sync.sh" && echo 'sync.sh syntax OK'

echo '--- article count formula (expect 193 = 254 seeds - 61 stubs) ---'
python3 - "$WORK" <<'PY'
import glob, os, sys
work = sys.argv[1]
htmls = glob.glob(os.path.join(work, '**', '*.html'), recursive=True)
chrome = {'index.html', 'search.html', 'README.html'}
def is_stub(f):
    return 'http-equiv="refresh"' in open(f, encoding='utf-8', errors='replace').read()
stubs = sum(1 for f in htmls if is_stub(f))
real = [f for f in htmls if os.path.basename(f) not in chrome and not is_stub(f)]
print('html total', len(htmls), '| stubs', stubs, '| articles', len(real))
PY

echo '--- churn rule: timestamp-only change should NOT trigger a commit ---'
cd "$REPO" || exit 1
git stash -q -u 2>/dev/null || true
sed -i 's/离线存档/离线存档X/' README.html
[ -f README.md ] && sed -i 's/离线快照/离线快照X/' README.md
git add -A
echo "churn(t only) = [$(git diff --cached --name-only | grep -vE '^README\.(html|md)$' | head -1)]"
git restore --source=HEAD --staged --worktree -- README.html README.md 2>/dev/null || git checkout -f -- README.html

echo '--- churn rule: a real page change SHOULD trigger a commit ---'
git restore --source=HEAD --staged --worktree -- . 2>/dev/null
printf '<p>probe</p>\n' >> Blackout.html
git add -A
echo "churn(page)   = [$(git diff --cached --name-only | grep -vE '^README\.(html|md)$' | head -1)]"
git restore --source=HEAD --staged --worktree -- . 2>/dev/null
git stash drop -q 2>/dev/null || true
echo "worktree clean: [$(git status --porcelain | head -3)]"
