# Changelog

## 2026-12-31
- Simplified workflow presets (`Full`, `Minimal`, `Both (Minimal + Full)`, `Custom`) and added structured release notes with optional `release_changelog` input.
- Documented all custom patches on top of upstream WildKernels in `README.md` and added `AI_BUILD_GUIDE.md` for AI-assisted builds and customization.

## 2026-12-29 (`x9u-6.12.81-r6`)
- Masked `AVD_FLAGS_PERMISSIVE` in `susfs_security_compute_av_user()` for unprivileged queries under `selinux_hide`.
- Hardened ABI-free BBRv3 (`tcp_bbr3.c`): fixed duplicate `BTF_KFUNCS` registration with `tcp_bbr.c`, switched init allocation to `GFP_ATOMIC | __GFP_NOWARN` with NULL guards, and set `bbr3` as default TCP congestion control.
- Updated audited BakaSU pin to `177b0144` and bundled matching `arm64-v8a` / `universal` Manager APKs into GitHub Releases.
- Added built-in `adbroot` SELinux type hiding via SUSFS (`selinux_policy_commit()`).

## 2026-12-28 (`x9u-6.12.81-r2`)
- Initial Kleaf GKI 2.0 (`android16-6.12-2026-06` / `6.12.81`) builder with BakaSU, SUSFS v2.4.0, Baseband Guard, Networking (BBR/FQ/CAKE/WireGuard/IPSet/CIFS), BPF stack, NTSync, USB Arsenal, DroidSpaces, stock KMI preservation, and strict `0`-drift ABI gate.
