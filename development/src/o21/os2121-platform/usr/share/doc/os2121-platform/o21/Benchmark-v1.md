# Start on each device

Use this private test build inside the OS2121 Linux desktop. It supports ARM64 and AMD64. It does not install on macOS. Save the original setup and the checksum supplied separately. Compare the SHA-256 of your download before first launch. The embedded pilot key verifies the inner package against this installer only. It grants no OS update or third-party authority.

Use OS2121 Terminal from Downloads. Replace the filename if your browser renamed it. Never run this with sudo.

cd "$HOME/Downloads"
/usr/bin/python3 -I OS2121-Benchmark-Setup.pyz

The prompt offers Install for me or Run portable. No system services or GPU settings are changed. A private 16 KiB sample persists in the state folder across tests. Its integrity does not prove your other data survived. The pilot uses Python 3.11+, GTK 3, PyGObject and OpenSSL 3 already on the system. OS2121 Hub may not show new launchers. Reopen Setup, or run this installed copy from Terminal.

/usr/bin/python3 -I "$HOME/.local/share/os2121-benchmark/OS2121-Benchmark.pyz"

# A fair comparison

Run Quick first. For a comparable Full baseline, fix screen size, power state, VM CPU and memory, browser profile and host load. Allow the system to settle and keep the screen awake. Full takes about 31 minutes. Avoid other work. Save a second pre-update result if practical. Stop discards incomplete system runs.

Quick samples five seconds of idle time and three workload trials. Full uses three ten-minute idle windows and seven workload trials. Startup comes from systemd where available. It ends before you can necessarily type. GTK launch measures the elapsed time until a new test window has drawn and its process exits. Frame-clock estimates refer to this app only. The compression test uses fixed data and up to four workers. Each file trial checks 16 MiB in this user’s temporary area with a synchronized write and a buffered read. This is not a raw disk speed test.

Browser and Guided are separate, opt-in sessions. Keep the same Chromium profile and viewport. Browser uses a repeating ten-second 720p local clip, optional stereo tones and 30 interface updates per trial. Import the downloaded JSON right away. Give the incoming file a new name if Chromium asks. No automatic network probes, microphone recording, AI calls, power changes, login changes or reboot actions are included.

For guided timing use a stopwatch or external recording with consistent endpoints. Repeat launch to first accepted character on the same app. For voice, use the same harmless words and time to first text or Stop. A single assisted sample is indicative only. Do not paste personal information. Dictation scoring discards words. Only the error percentage is saved. A missing microphone or an unapproved action needs separate review. No benchmark authorizes a release.

# Keep the original results

Reports are stored under ~/OS2121/Generated/Benchmark. History → Back up runs saves the JSON and readable HTML plus a random profile identifier. Copy the backup to a private location off the machine. Use the same setup file after the structural update. Run the same modes, then History → View the newer run → Compare → Use baseline. Each anonymous profile is local to one installation. Never share it with another machine or copy it into a new VM. A VM clone must have its own profile before independent testing.

Use Import JSON to restore an earlier result on the same profile. If the profile was lost, preserve any new results first. Restore the original test-profile file to ~/.local/state/os2121-benchmark/ only on the same unchanged installation. Reports contain OS, browser, CPU, graphics, timing and generic hardware details. Do not publish them without reviewing them.

The comparison reports after minus before. Rates use percentage points. Fewer than three readings request another run. A directional result must exceed 10%, a per-metric floor and twice the larger median absolute deviation. This is a screening rule, not a statistical guarantee. Recheck changed conditions and outliers. Raw values are in JSON. A missing measurement is different from a failure.

# Removal and recovery

Reopen the original setup and choose Remove. Only matching app files and shortcut are removed. This leaves the profile, reports and local test page in place. You may remove the local page under ~/.local/state/os2121-benchmark/browser after closing Chromium. No automatic deletion of reports. Unfinished writes after a forced power loss may leave scratch files in the state folder.

# O21 Package Builder · private v1 profile

Run the same setup with --help for tools. Export the project into a new directory with --export-source Benchmark-source. Build an exact signed copy with --build Benchmark-source --output Copy.o21 and verify with --verify Copy.o21. The builder also accepts a separate offline developer Ed25519 key via --key for a changed prototype. Never use an OS release key. This installer accepts only the exact first-party package bundled here. No developer private key is included.

OS2121-Benchmark.o21 is a deterministic ZIP containing o21.json, o21.sig, pilot.pub, Python app modules, the test page, video and this guide. The manifest declares architecture, entry point, access and content hashes. The installer verifies the pinned digest, exact file list, manifest, contents and signature before loading. The .pyz holds the installer, builder, GTK support and .o21. It remains the installed runtime. No general package association or third-party store is added.
