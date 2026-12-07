# OS2121 internet installer

The release image boots ARM64 UEFI guests in VMware Fusion on Apple silicon. Debian Installer obtains the base system and package dependencies from Debian. The OS2121 desktop, platform, agents, feedback, shell, and updates packages travel on the ISO. Internet access is required during installation.

## Rebuild

Install Python 3.11 or newer, Go 1.22 or newer, an ARM64 C toolchain (Debian packages gcc-aarch64-linux-gnu and libc6-dev-arm64-cross on an x86 build machine), curl, xorriso, GNU cpio, mtools, and dpkg. On native ARM64 set `CC_ARM64=cc`. Build the six OS2121 packages for the same release into an empty folder. The package builder supplies the update repository's public key and signed source configuration. Keep signing secrets outside the source tree and installation media.

Run from the repository root:

```sh
tools/build-iso --debs /path/to/debs --output /path/to/OS2121-Magnesium-0.1.2-arm64-netinst.iso
```

Use `--base-iso /path/to/mini.iso` for an existing Debian 13.8 ARM64 **netboot mini.iso**. The script verifies its pinned SHA-256. This digest was checked against Debian's signed `trixie/InRelease`, which authenticates `main/installer-arm64/20250803+deb13u8/images/SHA256SUMS`.

The ordinary menu entry launches the native Magnesium setup on the virtual display. Users select regional and keyboard settings, a network adapter, display preferences and a local account. The storage page enumerates attached disks. An explicit confirmation names the disk to erase. The graphical screen follows each actual Debian progress operation through completion and waits for a restart. When Debian asks for a choice, confirmation, text, or password, Magnesium displays the actual question and submits the answer to the running installer. For other question types, it opens the native form on the installer console. An unsupported display offers a named retry or advanced-install choice. Advanced installation and serial installation are also available directly from the boot menu.

The ARM64 installer renderer builds directly from `installer/magnesium-ui`. The cdebconf relay uses the pinned 0.280 frontend API and the stock Debian newt module. Its ABI headers and license are under `installer/cdebconf`. The builder includes a dependency closure from Debian's pinned ARM64 kernel package so the VMware display and virtual storage are available during setup. Pass `--kernel-package` or `--password-package` to reuse local copies of the signed-index-pinned kernel or whois package.

The reduced EFI partition carries the upstream signed ARM64 shim and GRUB. The installation entry passes the upstream kernel and initrd and an additional initramfs containing installer settings and release packages. Rescue boots the original initrd independently. A real disk selection and final partition confirmation are required. Setup also asks the user to create their own Debian login.

`/var/log/installer/os2121-install.log` records the package installation and status assertions on the target disk. Interrupted installations can rerun the late installation step from the installer. Remove the installer media after installation when prompted.

For subsequent installer releases, refresh the Debian kernel and matching installer digest together. Debian replaces network installer kernel modules at point releases. Previously installed guests continue to update through APT. Recheck interactive setup and the first graphical session on the target Fusion release before widening distribution.
