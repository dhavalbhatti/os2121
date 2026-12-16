# Magnesium 0.21.4-1 · Desktop motion

Published to **Alpha and Beta** on 16 December 2026. See the [release record](RELEASE.json) for the source commit, package and catalog hashes, deployment times and verification scope. The two suites use the same package hashes and independently signed metadata. Stable and legacy stay at 0.21.3-1. Native Chromium and Terminal window handling is unchanged. See [release notes](src/notes.txt).

## Build the seven packages

This is a reproducible incremental source tree. It uses the signed 0.21.3-1 distribution as the parent. The parent is pinned in references/previous-live.json. The public verification key, expected fingerprint, content hashes and original signed catalog are checked. The bootstrap tool downloads missing parent indexes by hash and original packages by version. Use a clean checkout on Debian 13 with Python 3, curl, sqv, dpkg-dev, xz-utils, APT and Node.js. Use the directory containing this file.

```sh
python3 -B src/bootstrap.py
bash build.sh
sha256sum -c qa/unsigned.sha256
python3 -B qa/validate.py
python3 -B qa/scope.py
python3 -B qa/channels.py
python3 -B qa/safety.py
```

The build runs isolated APT simulations. It normalizes timestamps on every file and directory. The hash list covers all unsigned outputs. No signing material, signing authority or publish step is included. Build in a disposable checkout as an unprivileged user. Source consists of the complete changed shell files in src/overlay, theme tokens, the compiler, release notes and the version updates in src/build.py. The four changed shell outputs include generated palette.css. Use the token source for future edits. Unmodified runtime files are inherited from the verified parent, including bundled libraries and artwork. Reconstruction of historical authoring sources remains separate.

## Test without a logged-in account

The optional browser tests require Python Playwright and the HEADLESS variable set to the absolute path of a Chromium headless executable. The GTK parser uses system Python with the Gtk 3 introspection library.

```sh
for test in motion press desktop review
do
  python3 -B "qa/$test.py" || exit 1
done
/usr/bin/python3 -B qa/native.py
```

The host is synthetic. These tests check input order, panel state, cleanup and window behavior. They cannot measure WebKitGTK frame pacing on VMware. Test the installed build on ARM64 VMware with the existing graphics setting and Motion On. Compare Eclipse with Type a command. Check all six panels, repeated close and reopen, then Calculator through Hub and Stack. Test hold-to-speak separately. Reduced and Off should still suppress animation. Record the package version, selected channel and any long pauses after release. Keep user data out of recordings.

## Recovery and release integrity

A normal update preserves the channel and graphics preference. Save work and restart after installation. The existing Updates recovery option handles interrupted package configuration. If necessary, the user can select the bundled recovery desktop on the next sign-in by creating the empty marker `$HOME/.config/os2121/desktop-recovery` and remove that marker to return. This fallback changes the desktop entry page, leaving installed package versions in place.

Keep catalog version and suite checks intact. Confirm new hashes against the approved source commit. Never overwrite an existing pool object with different bytes. Only the Alpha and Beta suite pointers are in scope. A later corrective release must advance the version. The archive key and all private device evidence stay out of source control.

## Verify a signed release archive

The signed release archive includes dist, manifest.json and the delivery reports. A checkout rebuilds the unsigned outputs. The repository keeps the verification scripts and [hashes](RELEASE.json) separate from distribution binaries. In a fresh extraction of the signed archive, before rebuilding, run the following checks.

```sh
sha256sum --quiet -c SHA256SUMS
python3 -B service/plan.py --to alpha --to beta | cmp reports/plan.json -
```

The optional online check `python3 -B qa/public_check.py both` compares live responses to this snapshot and refreshes its local report. Run it on a disposable copy. Later promotions will change the result.
