# OS2121 Magnesium

An installable Debian 13 desktop for using your own ChatGPT, Claude or Gemini account. This release targets a 64-bit ARM guest in VMware Fusion on Apple silicon. The desktop and applications are shared packages for future machine targets.

## Magnesium 0.1.2

The ARM64 internet installer is designed for the Mac version of VMware Fusion. The default installer presents Magnesium's region, display, network, disk, account and review controls. The selected disk is erased only after confirmation. A separate service-console path is available for install or rescue work. Debian supplies the kernel and the network-fetched base packages.

Version 0.1.2 revises the installer’s handling of follow-up questions during setup. If you are replacing a stalled 0.1.1 installation, power off that VM, attach the 0.1.2 ISO, and boot from the virtual CD/DVD. Select the intended disposable virtual disk when you review the installation.

## Install in VMware Fusion

1. Create a new ARM64 Linux virtual machine with UEFI. Choose Debian 13 ARM64 in the guest list if available. Attach the OS2121 ISO as the bootable CD/DVD and connect the virtual network adapter. Use the manual installation option.
2. As a starting configuration, assign 4 virtual CPUs, 8 GB RAM and a 40 GB or larger virtual disk. Enable the VM's full-resolution Retina display and automatic guest resizing if Fusion offers them. For voice input, connect the guest sound device and allow Fusion to use the host microphone.
3. Choose the default Magnesium installation entry. Set your region, keyboard, time zone and display preference. Use the network adapter provided by Fusion, create the local login, and select a blank virtual disk. Check the disk on the review screen before confirming installation. Keep networking connected while Debian downloads the base and desktop dependencies.
4. At completion, detach the installer ISO if necessary and boot from the virtual disk. Sign in with your new Linux user. Choose an AI workspace on the desktop, or set up your account later. Keep this VM for updates.

## Use the desktop

- The Hub opens apps and system settings. The three provider web workspaces use separate persistent Chromium profiles and official sign-in pages. Their web features follow your account's access and service availability.
- The agent tools entry opens an optional, isolated official client. The client asks before downloading its vendor software. It uses a separate official sign-in flow. Choose your account's subscription or included allowance. OS2121 provides no API key.
- In a connected official client, try asking it to save a Markdown draft, share text from a file you choose, or change output volume. The desktop asks for approval and shows what the tool will do. The eye beside the microphone controls whether this provider can request a window title or screenshot. You choose a window, review the result and approve each share. The provider's website and its command-line client are separate sessions.
- Notes, local history, saved custom tools and files are available during a network outage. The microphone button listens for a short English desktop command. The command list in the shell shows available actions.
- Open **Hub → Apps → Projects** to save and restore a named workspace with its app layout, selected file and note. **Agent tools → Second opinion** prepares a local copy in Shared and opens the chosen provider when requested. You select any attachment yourself.
- Files has Projects, Downloads, Shared, Generated and Chats tabs. It previews PDF pages, images, supported audio/video, Word text, slides and first-sheet spreadsheet contents. Text and CSV edits have recoverable local drafts. The Chats tab works with local files and exports.
- App Builder saves offline checklist, counter and timer tools. The desktop also includes Calculator, Chromium, Audio Recorder, Screenshot, quick settings, window stacking, split view and Focus audio.
- For layout recovery, open **Settings → System → Restore desktop layout**, or choose **Magnesium Recovery** as the session on the local login screen.
- Open **Settings → Display** for guest resolution, tools and scaling. Automatic scaling uses the guest display dimensions. Manual scale is available for host displays with ambiguous density.
- Feedback keeps private local drafts. The optional mail receiver and delivery configuration are documented in [feedback](feedback/README.md). Online submission is enabled only when a receiver is configured.

## Updates

Open **Settings → Updates**, check the repositories, review the packages and install. Use the administrator password created during installation. Reopen the affected app, sign out for session changes, or restart for kernel/firmware changes as indicated. Debian supplies its own packages. OS2121 packages come from the signed APT feed in this repository. The installer contains the OS2121 public signing key. The update-signing private key is outside this repository.

The 0.1.2 ISO includes **System details** in Updates. Earlier installations can receive the revised desktop, workspace integrations and updater from this same signed feed. Use the new ISO to get the revised pre-installation experience on a new virtual disk.

## Rebuild

Use release-0.1.2 for this installer or release-0.1.0 for the first installer baseline. The main branch follows the current update packages. Use a Debian 13 build machine with Python 3, GnuPG, dpkg-dev, xorriso, cpio, curl, mtools, gzip, xz-utils and the Go compiler. See installer/README.md for the installer-specific build inputs. Run from this checkout:

```sh
tools/build-packages out/debs
tools/build-iso --debs out/debs --output out/OS2121-Magnesium-0.1.2-arm64-netinst.iso
sha256sum out/OS2121-Magnesium-0.1.2-arm64-netinst.iso
```

The ISO builder verifies the pinned Debian ARM64 installer checksum. The OS2121 packages are included on the image. Debian desktop, browser, firmware and VMware guest packages are fetched over the network during installation. The first physical target and AMD64 installer are separate validation milestones.

## Publish a package update

Change the component under `packages/` and increment its Debian version in `DEBIAN/control`. To deliver a new component to existing installations, add a dependency to `os2121-desktop` and bump its version too. Build the packages, keep previously published versions in the package pool and rebuild the signed repository using the trusted maintainer signing key. The key fingerprint is `D4A1 76C4 DD88 E1F8 DF4A 1B59 9523 17A0 A393 7E3A`.

```sh
tools/build-feed --debs out/debs --out apt --gpg-key D4A176C4DD88E1F8DF4A1B59952317A0A3937E3A
```

Commit the source, package pool and signed `apt/dists` metadata together. Check for updates from an installed guest. Preserve versioned user data when changing its format. Use a fresh virtual disk to test first installation.

Debian components retain their upstream notices and licenses. See the installed packages under `/usr/share/doc`.
