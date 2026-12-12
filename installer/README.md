# OS2121 Magnesium 0.2.0 installer

This release adapts the installer from the original Voice OS 0.4.0 Internet ARM64 ISO. That release used Debian 13.8's graphical netboot installer and an installer recipe named installer030. The OS2121 build uses its graphical-first boot flow, native welcome and completion dialogs, keyboard/account/disk questions, and package-mirror defaults. Use it on VMware Fusion with an ARM64 UEFI guest and internet access.

## Install

Boot the ISO and let the highlighted graphical entry start. Debian's GTK installer handles mouse and keyboard input. Choose the language, keyboard, local account and virtual disk. The network preflight checks the signed Debian archive index before partitioning. Review the selected disk before confirming any partition changes. The installer chooses the Magnesium package set and downloads its Debian dependencies. A separate keyboard entry is available.

Disconnect the ISO at the completion prompt, restart and enter the password for the preselected Linux account. The installed desktop launches the existing Magnesium workspace chooser. The web workspace and the optional native client each have their own sign-in. Screen awareness starts on and you review images before sharing. VMware Tools and the Retina display controls are included.

## Build an ARM64 internet ISO

Use Python 3.11 or later with Pillow, DejaVu Sans, curl, gzip, cpio, xorriso and Debian package tools. Building the desktop packages also requires GnuPG. The GTK banner and boot menu take the release number from the desktop package. From the repository root:

```sh
tools/build-packages out/debs
tools/build-iso --netboot --debs out/debs --output out/OS2121-Magnesium-0.2.0-arm64-internet.iso
sha256sum out/OS2121-Magnesium-0.2.0-arm64-internet.iso
```

To rebuild from the historical media, pass --base-iso with Voice-OS-0.4.0-Internet-arm64.iso and --text-initrd with Debian's matching ARM64 text initrd.gz. The original Voice OS image has SHA-256 335ebb1cbe914c70657d912b1387e370e821d4f5dc67ec703fa97c5fa7a0340a. The OS2121 image carries its own six packages. Their installed applications, provider sessions and data belong to OS2121.

The Debian mirror must carry installer components matching the image's kernel. For a new Debian point release, update the pinned installer inputs and their digests together, then build new media. Desktop updates for installed guests use APT.
