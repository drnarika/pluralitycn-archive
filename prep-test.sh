#!/usr/bin/env bash
# Prepare the host for a manual test run: stop the timer, clear leftovers, reinstall driver.
systemctl stop pluralitycn-sync.timer || true
systemctl stop pluralitycn-sync.service || true
sleep 1
pkill -f 'bin/pacer[.]py' || true
sleep 1
install -m 0755 /srv/pluralitycn-archive/staging/sync.sh /srv/pluralitycn-archive/bin/sync.sh
bash -n /srv/pluralitycn-archive/bin/sync.sh && echo 'sync.sh syntax OK'
echo "timer active: $(systemctl is-active pluralitycn-sync.timer)"
ss -ltn | grep '172.17.0.1:443 ' || echo 'docker0:443 free'
pgrep -fa 'pacer[.]py' || echo 'no pacer running'
