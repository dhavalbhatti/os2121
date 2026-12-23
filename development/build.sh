#!/bin/sh
set -eu
umask 022
export LC_ALL=C.UTF-8 TZ=UTC
python3 -IB src/build.py "$1" "$2"
sha256sum -c qa/unsigned.sha256
