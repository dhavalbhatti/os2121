set -euo pipefail
umask 022
export PYTHONDONTWRITEBYTECODE=1
test ! -f dist/live.json
test ! -d dist/releases
test ! -d dist/channels
test ! -f dist/apps/dists/alpha/InRelease
rm -rf dist/indexes
python3 src/build.py
python3 src/index.py
dash -n build/os2121-updates/DEBIAN/postinst
node --check build/os2121-shell/usr/share/os2121/shell/updates.js
python3 qa/apt.py
