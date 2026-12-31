# AI Dev Tool Build & Customization Guide

This document is written for developers and AI coding assistants (Cursor, Claude Code, Antigravity, Copilot, etc.) adapting **X9U-GKI-Kernel** to a new `android16-6.12` patch level, another GKI 2.0 device, or additional kernel patches.

---

## 1. Repository Map

| Path | Responsibility |
| :--- | :--- |
| `.github/workflows/x9u-build.yml` | Entry-point `workflow_dispatch` workflow: pins/resolves component commits, selects `Full` / `Minimal` / `Custom` presets, invokes `build.yml`, fetches matching Manager APK, and publishes GitHub Releases. |
| `.github/workflows/build.yml` | Core Kleaf (`tools/bazel`) build pipeline: syncs AOSP `kernel/common`, applies root/SUSFS/feature patches, compiles `//common:kernel_aarch64`, enforces `abi-gate`, verifies `.config`, and packages `AnyKernel3.zip`. |
| `.github/actions/` | Reusable composite actions inherited from `WildKernels/GKI_KernelSU_SUSFS` (`download-kernel`, `root-setup`, `susfs`, `bbg`, `networking`, `ntsync`, `usb-arsenal`, `droidspaces`, `abi-gate`, `build-kernel`, etc.). |
| `.github/scripts/enable_bbrv3_default.py` | Post-patches `.github/patches/bbrv3/bbrv3_6.12.patch` (`net/ipv4/tcp_bbr3.c`): removes duplicate BTF kfunc IDs, switches init alloc to `GFP_ATOMIC \| __GFP_NOWARN` + NULL guards, and sets `bbr3` as default TCP CC. |
| `.github/scripts/susfs_hide_rom_selinux_types.py` | Registers built-in ROM SELinux types (default: `adbroot`) into SUSFS `SUS_TYPE_HLIST` inside `selinux_policy_commit()`. |
| `.github/scripts/susfs_mask_permissive_flag.py` | Clears `AVD_FLAGS_PERMISSIVE` at `out:` of `susfs_security_compute_av_user()`. |

---

## 2. Hard Invariants (Do Not Break These)

1. **Match the target ROM's exact GKI branch & KMI first:**
   - Extract the stock `boot.img` kernel banner (`Linux version 6.12.<sublevel>-android16-<kmi>-...`) and `IKCONFIG` (`CONFIG_ARM64_4K_PAGES` vs `16K`, `CONFIG_LTO_*`, compiler version).
   - Set `os_patch_level` and `sublevel` to match (e.g. `2026-06` / `81`, `2026-09` / `92`).
   - Keep `keep_kmi: true` so vendor modules see the expected KMI version string.
2. **Never bypass `abi-gate`:**
   - Every build runs `.github/actions/abi-gate`, comparing `Module.symvers` CRCs against stock `abi_gki_aarch64.stg`.
   - Any patch that alters exported struct layouts (`include/linux/tcp.h`, `include/linux/fs.h`, `include/linux/mm_types.h`, `struct rq`, etc.) will drift CRCs and break prebuilt vendor `.ko` modules. Keep `differ from stock: 0`.
3. **Keep `use_perf: false` unless explicitly tested on-device:**
   - Aggressive MM/F2FS/struct-alignment patches frequently conflict with OEM vendor memory modules (e.g. Qualcomm/Oplus `osvelte` / DMA heap modules) and can trigger `BUG: Bad page state` / RCU stalls under heavy I/O.
4. **Never apply `bbrv3_6.12.patch` without `enable_bbrv3_default.py`:**
   - Without `enable_bbrv3_default.py`, `tcp_bbr3.c` collides with in-tree `tcp_bbr.c` on `BTF_KFUNCS_START(tcp_bbr_check_kfunc_ids)` (failing `vmlinux` link with `Error 255`) and allocates with `GFP_KERNEL` inside atomic `tcp_congestion_ops.init()`.
5. **Keep custom Python patchers strict and idempotent:**
   - Slice the exact target function body before replacing anchors.
   - Exit non-zero immediately if an anchor is missing or appears more than once (fail-loud; never silently skip).
   - Re-running the script on an already-patched file must succeed cleanly (`[=] already patched`).
6. **Release job `-R` flag:**
   - `publish-release` does not run `actions/checkout`; always pass `-R "${{ github.repository }}"` to `gh release create`.

---

## 3. Common Tasks (Copy-Paste Prompts for AI Tools)

### A. Update to a Newer `android16-6.12` Patch Level
- Inspect the target ROM's `boot.img` banner to confirm the new `YYYY-MM` and `sublevel`.
- Update defaults in `.github/workflows/x9u-build.yml` (`os_patch_level`, `sublevel`) or pass them at dispatch time.
- Dry-run all custom scripts against the new AOSP `security/selinux/ss/services.c`, `net/ipv4/Kconfig`, and `net/ipv4/Makefile` before pushing.

### B. Bump Root or SUSFS Audited Pins
- Update `PIN_BAKASU` / `PIN_KERNELSU` / `PIN_SUKISU_ULTRA` / `PIN_SUSFS_6_12` in `.github/workflows/x9u-build.yml`.
- Always use full 40-character commit SHAs verified to compile cleanly together on `android16-6.12`.

### C. Add a New Kernel Patch Safely
1. Prefer a small, self-contained Python patcher in `.github/scripts/` over fragile line-number diffs when targeting files also touched by SUSFS (e.g. `services.c`, `task_mmu.c`).
2. Wire it into `.github/workflows/build.yml` right after the feature it depends on, gated by `inputs.feature_set`.
3. Test locally against the real AOSP `kernel/common` file (fetched via `android.googlesource.com/.../?format=TEXT | base64 -d`) + SUSFS patch applied in CI order.
4. Confirm idempotency and negative-case failure before committing.

---

## 4. Pre-Push Local Verification Commands

```bash
# 1. Check Python syntax across all helper scripts
python3 .github/scripts/validate_python.py

# 2. Check GitHub Actions workflow & composite action YAML
python3 .github/scripts/validate_workflows.py
# (Or if PyYAML is not installed locally:)
ruby -ryaml -e 'Dir.glob(".github/workflows/*.yml").each { |f| YAML.load_file(f); puts "OK: #{f}" }'

# 3. Verify no stray __pycache__ or temporary files
git status -s
```
