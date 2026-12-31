# X9U-GKI-Kernel

KMI-clean GKI 2.0 (`android16-6.12`, 4K) kernel builder with BakaSU (or KernelSU / KernelSU-Next / SukiSU-Ultra), SUSFS, Baseband Guard, and hardened BBRv3.

Built on top of [WildKernels/GKI_KernelSU_SUSFS](https://github.com/WildKernels/GKI_KernelSU_SUSFS) with a streamlined `android16-6.12` workflow and additional stability/SELinux patches verified by a strict `0`-drift GKI ABI gate.

---

## Features

- **Root**: BakaSU (default), KernelSU-Next, KernelSU, SukiSU-Ultra, or No Root — with matching Manager APK bundled into Releases
- **SUSFS**: `susfs4ksu` (`gki-android16-6.12`) + `/proc/config.gz` stock spoofing + Unicode Bypass Fix
- **Security**: Baseband Guard (BBG)
- **Networking**: ABI-free **BBRv3** (default in `Full`), BBR, FQ/CAKE, WireGuard, IPSet, IPv6 NAT, TTL Target, CIFS
- **System & Extras**: OverlayFS, TMPFS XATTR / POSIX ACL, BTF / eBPF / FUSE-BPF, NTSync, USB Arsenal, DroidSpaces
- **Stock Built-ins Retained**: `CONFIG_ZRAM_MULTI_COMP` (LZ4/ZSTD), `CONFIG_USB_CONFIGFS_F_UVC`
- **Verification**: Strict Kleaf KMI + `Module.symvers` ABI gate (`0` CRC drift vs stock `abi_gki_aarch64.stg`)

---

## Custom Patches (On Top of Upstream WildKernels)

| File | What Was Changed |
| :--- | :--- |
| [enable_bbrv3_default.py](.github/scripts/enable_bbrv3_default.py) + [bbrv3_6.12.patch](.github/patches/bbrv3/bbrv3_6.12.patch) | Integrates an ABI-free 6.12 BBRv3 port (`net/ipv4/tcp_bbr3.c`) without touching shared TCP headers; removes duplicate `BTF_KFUNCS` registration colliding with in-tree `tcp_bbr.c`; replaces `GFP_KERNEL` with `GFP_ATOMIC \| __GFP_NOWARN` + NULL guards in `bbr3_init()` / callbacks; sets `bbr3` as default TCP congestion control. |
| [susfs_hide_rom_selinux_types.py](.github/scripts/susfs_hide_rom_selinux_types.py) | Hooks `selinux_policy_commit()` in `security/selinux/ss/services.c` so built-in ROM SELinux types (such as `adbroot`) already present in the boot policy are registered into SUSFS `SUS_TYPE_HLIST` without changing any kernel struct or ABI. |
| [susfs_mask_permissive_flag.py](.github/scripts/susfs_mask_permissive_flag.py) | Clears `AVD_FLAGS_PERMISSIVE` at the `out:` exit path of `susfs_security_compute_av_user()` (unprivileged `UID >= 10000` queries under `selinux_hide` only), leaving the original `security_compute_av_user()` and actual SELinux policy untouched. |
| [x9u-build.yml](.github/workflows/x9u-build.yml) & [build.yml](.github/workflows/build.yml) | Single-target `android16-6.12` workflow (`Full` / `Minimal` / `Both` / `Custom`), preserves stock KMI generation suffix (`keep_kmi=true`), disables aggressive MM/F2FS/scheduler `Perf` patches by default for vendor module stability, packages flashable `AnyKernel3.zip` + SHA-256, and attaches matching Manager APK(s) to GitHub Releases. |

---

## Build

1. Fork this repository.
2. Open **Actions → Build X9U GKI Kernel (6.12) → Run workflow**.
3. Pick `build_preset` (`Full`, `Minimal`, `Both (Minimal + Full)`, or `Custom`), `os_patch_level` (e.g. `2026-06`), `sublevel` (e.g. `81`), and `root_flavor`.
4. Download the flashable `*-AnyKernel3.zip` and matching Manager APK from **Releases** (or workflow artifacts).

> Always back up your working stock `boot.img` before flashing.

---

## Guide for AI Dev Tools

Using an AI coding assistant (Cursor, Claude Code, Antigravity, Copilot, etc.) to adapt this repo for another device, kernel patch level, or custom patch? Read **[AI_BUILD_GUIDE.md](AI_BUILD_GUIDE.md)** first — it documents the repository layout, non-negotiable KMI/ABI guardrails, how to bump patch levels or pins, and the exact local validation commands to run before pushing.

---

## Credits

- [WildKernels/GKI_KernelSU_SUSFS](https://github.com/WildKernels/GKI_KernelSU_SUSFS)
- [Baka-SU/BakaSU](https://github.com/Baka-SU/BakaSU)
- [tiann/KernelSU](https://github.com/tiann/KernelSU) / [KernelSU-Next](https://github.com/KernelSU-Next/KernelSU-Next) / [SukiSU-Ultra](https://github.com/SukiSU-Ultra/SukiSU-Ultra)
- [simonpunk/susfs4ksu](https://gitlab.com/simonpunk/susfs4ksu)
- [vc-teahouse/Baseband-guard](https://github.com/vc-teahouse/Baseband-guard)
- [ravindu644/Droidspaces-OSS](https://github.com/ravindu644/Droidspaces-OSS) / [USB-Arsenal](https://github.com/ravindu644/USB-Arsenal)
- [osm0sis/AnyKernel3](https://github.com/osm0sis/AnyKernel3)

Licensed under GPL-3.0 (`LICENSE`, `THIRD_PARTY_NOTICES.md`).
