#!/usr/bin/env bash
# One-time install of the sync job on this host: scripts, repo clone, systemd timer.
set -euo pipefail

BASE=/srv/pluralitycn-archive
STAGE=$BASE/staging
BIN=$BASE/bin
REPO=$BASE/site-repo
REPO_URL=ssh://git@ssh.github.com:443/drnarika/pluralitycn-archive.git
SSH_CMD='ssh -i /root/.ssh/id_ed25519 -p 443 -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new'

mkdir -p "$BIN"
for f in pacer.py master-dump.py make-mirror.py add-search.py apply-style.py render-readme.py \
         publish-release.py check-mirror.py search.html sync.sh; do
  install -m 0755 "$STAGE/$f" "$BIN/$f"
done
echo "installed: $(ls $BIN)"

if [ ! -d "$REPO/.git" ]; then
  GIT_SSH_COMMAND="$SSH_CMD" git clone "$REPO_URL" "$REPO"
fi
( cd "$REPO"
  git remote set-url origin "$REPO_URL"
  git config user.name 'Narika'
  git config user.email 'drnarika@outlook.com'
  git config core.quotepath false
  git config --unset gc.auto 2>/dev/null || true )
echo "repo ready at $REPO ($( cd $REPO && git rev-parse --short HEAD ))"

install -m 0644 "$STAGE/pluralitycn-sync.service" /etc/systemd/system/pluralitycn-sync.service
install -m 0644 "$STAGE/pluralitycn-sync.timer" /etc/systemd/system/pluralitycn-sync.timer
systemctl daemon-reload
systemctl enable --now pluralitycn-sync.timer
systemctl list-timers 'pluralitycn-sync*' --no-pager
