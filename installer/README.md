# OS2121 internet installer

The release image boots ARM64 UEFI guests in VMware Fusion on Apple silicon. Debian Installer obtains the base system and package dependencies from Debian. The OS2121 desktop, platform, agents, feedback, shell, and updates packages travel on the ISO. Internet access is required during installation.

## Rebuild

Install Python 3.11 or newer, curl, xorriso, GNU cpio, mtools, and dpkg. Build the six OS2121 packages for the same release into an empty folder. The package builder supplies the update repository's public key and signed source configuration. Keep signing secrets outside the source tree and installation media.

Run from the repository root:

```sh
tools/build-iso --debs /path/to/debs --output /path/to/OS2121-Magnesium-0.1.0-arm64-netinst.iso
```

Use `--base-iso /path/to/mini.iso` for an existing Debian 13.8 ARM64 **netboot mini.iso**. The script verifies its pinned SHA-256. This digest was checked against Debian's signed `trixie/InRelease`, which authenticates `main/installer-arm64/20250803+deb13u8/images/SHA256SUMS`.

The reduced EFI partition carries the upstream signed ARM64 shim and GRUB. The installation entry passes the upstream kernel and initrd and an additional initramfs containing installer settings and release packages. Rescue boots the original initrd independently. A real disk selection and final partition confirmation are required. Setup also asks the user to create their own Debian login.

`/var/log/installer/os2121-install.log` records the package installation and status assertions on the target disk. Interrupted installations can rerun the late installation step from the installer. Remove the installer media after installation when prompted.

For subsequent installer releases, refresh the Debian kernel and matching installer digest together. Debian replaces network installer kernel modules at point releases. Previously installed guests continue to update through APT. Recheck interactive setup and the first graphical session on the target Fusion release before widening distribution.
