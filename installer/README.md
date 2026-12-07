# OS2121 Magnesium installer

Version 0.1.3 uses the official Debian 13.8 ARM64 netinst CD as its base. Select **Graphical install** in VMware Fusion on Apple silicon for Debian's graphical interface, or **Install** for keyboard-based setup. Connect the guest network adapter and allow access to a Debian package mirror. The CD includes Debian's installer modules and base system. The full Magnesium desktop and Chromium require additional Debian packages.

## What the user sees

Debian owns the installer screens, questions, mouse and keyboard input, partitioning, package selection, progress, errors and restart. The normal graphical screens use OS2121 header artwork fitted to the original header dimensions. Debian's fonts, widgets and translations remain available. Expert, rescue and accessibility options are available from the Debian boot menu.

The standard **Software selection** screen stays available. For a small installation, clear the Debian desktop environment and other desktop environments, and keep standard system utilities. OS2121 adds Magnesium separately. Set appearance, display scaling and AI accounts on the installed desktop.

## How the desktop is installed

The installer carries six OS2121 packages. Its pre-pkgsel hook stages their files inside the target and adds them to Debian's extra-package list, preserving previous entries. Debian's own software-installation step resolves the dependencies, including VMware guest tools, and reports package download failures. Its finish-install hook checks the package states, enables the Magnesium login session and cleans the staging directory. Both OS2121 hooks skip rescue mode. The OS2121 checks write to the installer syslog and to the target's /var/log/installer/os2121-install.log. If a package install fails, use Debian's installer menu to retry **Select and install software** after restoring mirror access.

## Rebuild and refresh

Use the repository's tools/build-packages and tools/build-iso commands. Pass --base-iso with a local copy of debian-13.8.0-arm64-netinst.iso to reuse a download. The builder checks the source image digest before modifying release media. The original netinst CD, SHA512SUMS and SHA512SUMS.sign are published together in Debian's versioned arm64/iso-cd directory.

When updating the installer to a new Debian point release, verify the CD checksum file against the Debian CD signing key, pin the new image digest, and review the native media layout, artwork locations and Debian package hook contracts. Rebuild the ISO to deliver the new installer. Previously installed guests get desktop and system packages through signed APT updates.
