# OS2121 Magnesium 0.23.12-1

The O21 Installer lets you review a local package before installation. This release supports OS2121 Benchmark 1.0.0 and identical copies of that package. It keeps comparison history on the device. VMware ARM64 and Intel Mac AMD64 field testing is pending.

## Reproduce the release

Use a fresh directory on Debian 13 with dpkg, dpkg-dev, sqv, patch, gzip, xz and Python 3.12.16. Use the signed 0.22.4-1 distribution as the parent and the original Benchmark v1 setup as the upstream application input. Their expected hashes are in src/inputs.json. The application input is also supplied in the OS2121 platform package under usr/lib/os2121/o21/.

Run bash build.sh PARENT_DIST OS2121-Benchmark-Setup.pyz with the public archive key in references/archive.gpg. The build creates unsigned outputs under dist and verifies them against qa/unsigned.sha256. It never installs packages or activates a channel. The comparison metadata for Beta is generated only for validation.

The integration sources are in src/o21. The patch shows the full text changes to the previous packages. The included measurement guide and version history describe the limits of the tests. Each installation needs its own baseline.
