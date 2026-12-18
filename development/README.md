# Magnesium 0.22.4-1 · private manual repair

Signed parent 0.22.0-3. Preserves the two main desktop corrections from the parked 0.22.3-1. Cancels a pending Ask or Review request on release and protects recovery desktop voice setup. No installation, publication or prior review votes.

On Debian 13 amd64 use Debian Python 3.13 first on PATH, Node 24, sqv and dpkg. In a clean copy run `umask 022`, `python3 -IB src/base.py`, `bash build.sh` and `sha256sum -c qa/unsigned.sha256`. Run the validate, scope, recovery, channels, safety and bridge scripts under qa separately with Python -IB. See the manual evidence archive for the offline voice tests. Require independent T1 and T2 reviews of identical final bytes.
