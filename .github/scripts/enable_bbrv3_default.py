#!/usr/bin/env python3
"""Fix tcp_bbr3.c BTF/atomic-alloc issues and set BBRv3 as default TCP CC.

WildKernels' ABI-free bbrv3_6.12.patch carries three bugs when built alongside
stock built-in CONFIG_TCP_CONG_BBR=y + CONFIG_DEBUG_INFO_BTF=y:
  1. Duplicate BTF_KFUNCS_START(tcp_bbr_check_kfunc_ids) & identically named
     __bpf_kfunc functions (bbr_init/bbr_main/...) colliding with tcp_bbr.c
     and causing resolve_btfids to fail vmlinux link with Error 255.
  2. kzalloc(sizeof(*bbr), GFP_KERNEL) inside tcp_congestion_ops.init(), which
     runs in softirq/atomic context (must be GFP_ATOMIC | __GFP_NOWARN).
  3. Missing NULL guards in top-level cong_ops callbacks if atomic alloc fails.

This script patches net/ipv4/tcp_bbr3.c cleanly, wires DEFAULT_BBR3 in
net/ipv4/Kconfig, and sets bbr3 as default in wild_defconfig.fragment.
"""

from __future__ import annotations

import pathlib
import re
import sys


def fix_tcp_bbr3_c(common: pathlib.Path) -> None:
    tcp_bbr3 = common / "net" / "ipv4" / "tcp_bbr3.c"
    if not tcp_bbr3.is_file():
        raise SystemExit(f"ERROR: {tcp_bbr3} not found")

    src = tcp_bbr3.read_text(encoding="utf-8")

    # 1. Remove duplicate BTF kfunc set & registration (tcp_bbr.c owns tcp_bbr_check_kfunc_ids).
    btf_block = (
        "BTF_KFUNCS_START(tcp_bbr_check_kfunc_ids)\n"
        "BTF_ID_FLAGS(func, bbr_init)\n"
        "BTF_ID_FLAGS(func, bbr_main)\n"
        "BTF_ID_FLAGS(func, bbr_sndbuf_expand)\n"
        "BTF_ID_FLAGS(func, bbr_skb_marked_lost)\n"
        "BTF_ID_FLAGS(func, bbr_undo_cwnd)\n"
        "BTF_ID_FLAGS(func, bbr_cwnd_event)\n"
        "BTF_ID_FLAGS(func, bbr_ssthresh)\n"
        "BTF_ID_FLAGS(func, bbr_tso_segs)\n"
        "BTF_ID_FLAGS(func, bbr_set_state)\n"
        "BTF_KFUNCS_END(tcp_bbr_check_kfunc_ids)\n"
        "\n"
        "static const struct btf_kfunc_id_set tcp_bbr_kfunc_set = {\n"
        "\t.owner = THIS_MODULE,\n"
        "\t.set   = &tcp_bbr_check_kfunc_ids,\n"
        "};\n"
    )
    if btf_block not in src:
        raise SystemExit("ERROR: expected BTF_KFUNCS block not found in tcp_bbr3.c")
    src = src.replace(btf_block, "", 1)

    reg_old = (
        "static int __init bbr3_register(void)\n"
        "{\n"
        "\tint ret;\n"
        "\n"
        "\n"
        "\tret = register_btf_kfunc_id_set(BPF_PROG_TYPE_STRUCT_OPS, &tcp_bbr_kfunc_set);\n"
        "\tif (ret < 0)\n"
        "\t\treturn ret;\n"
        "\treturn tcp_register_congestion_control(&tcp_bbr3_cong_ops);\n"
        "}\n"
    )
    reg_new = (
        "static int __init bbr3_register(void)\n"
        "{\n"
        "\treturn tcp_register_congestion_control(&tcp_bbr3_cong_ops);\n"
        "}\n"
    )
    if reg_old not in src:
        raise SystemExit("ERROR: expected bbr3_register() not found in tcp_bbr3.c")
    src = src.replace(reg_old, reg_new, 1)

    # 2. Rename all 9 __bpf_kfunc functions to bbr3_* and strip __bpf_kfunc so
    #    pahole/resolve_btfids never see duplicate BTF function entries vs tcp_bbr.c.
    kfunc_renames = [
        ("__bpf_kfunc static u32 bbr_tso_segs(", "static __maybe_unused u32 bbr3_tso_segs("),
        ("__bpf_kfunc static void bbr_cwnd_event(", "static void bbr3_cwnd_event("),
        ("__bpf_kfunc static u32 bbr_sndbuf_expand(", "static u32 bbr3_sndbuf_expand("),
        ("__bpf_kfunc static void bbr_main(", "static void bbr3_main("),
        ("__bpf_kfunc static void bbr_init(", "static void bbr3_init("),
        ("__bpf_kfunc static void bbr_skb_marked_lost(", "static __maybe_unused void bbr3_skb_marked_lost("),
        ("__bpf_kfunc static u32 bbr_undo_cwnd(", "static u32 bbr3_undo_cwnd("),
        ("__bpf_kfunc static u32 bbr_ssthresh(", "static u32 bbr3_ssthresh("),
        ("__bpf_kfunc static void bbr_set_state(", "static void bbr3_set_state("),
        ("\t.init\t\t= bbr_init,", "\t.init\t\t= bbr3_init,"),
        ("\t.cong_control\t= bbr_main,", "\t.cong_control\t= bbr3_main,"),
        ("\t.sndbuf_expand\t= bbr_sndbuf_expand,", "\t.sndbuf_expand\t= bbr3_sndbuf_expand,"),
        ("\t.undo_cwnd\t= bbr_undo_cwnd,", "\t.undo_cwnd\t= bbr3_undo_cwnd,"),
        ("\t.cwnd_event\t= bbr_cwnd_event,", "\t.cwnd_event\t= bbr3_cwnd_event,"),
        ("\t.ssthresh\t= bbr_ssthresh,", "\t.ssthresh\t= bbr3_ssthresh,"),
        ("\t.set_state\t= bbr_set_state,", "\t.set_state\t= bbr3_set_state,"),
    ]
    for old, new in kfunc_renames:
        if old not in src:
            raise SystemExit(f"ERROR: expected {old!r} not found in tcp_bbr3.c")
        src = src.replace(old, new, 1)

    # 3. Fix softirq/atomic context allocation bug (GFP_KERNEL -> GFP_ATOMIC | __GFP_NOWARN)
    #    and ensure *slot is initialized to NULL before allocation.
    alloc_old = (
        "\tstruct bbr **slot = (struct bbr **)inet_csk_ca(sk);\n"
        "\tstruct bbr *bbr = kzalloc(sizeof(*bbr), GFP_KERNEL);\n"
        "\n"
        "\tif (!bbr)\n"
        "\t\treturn;\n"
        "\t*slot = bbr;\n"
    )
    alloc_new = (
        "\tstruct bbr **slot = (struct bbr **)inet_csk_ca(sk);\n"
        "\tstruct bbr *bbr;\n"
        "\n"
        "\t*slot = NULL;\n"
        "\tbbr = kzalloc(sizeof(*bbr), GFP_ATOMIC | __GFP_NOWARN);\n"
        "\tif (unlikely(!bbr))\n"
        "\t\treturn;\n"
        "\t*slot = bbr;\n"
    )
    if alloc_old not in src:
        raise SystemExit("ERROR: expected kzalloc block not found in bbr3_init()")
    src = src.replace(alloc_old, alloc_new, 1)

    # 4. Add NULL guards to top-level callbacks in case atomic alloc ever returns NULL.
    null_guards = [
        (
            "static void bbr3_cwnd_event(struct sock *sk, enum tcp_ca_event event)\n"
            "{\n"
            "\tstruct tcp_sock *tp = tcp_sk(sk);\n"
            "\t(void)tp;\n"
            "\tstruct bbr *bbr = bbr_ca(sk);\n",
            "static void bbr3_cwnd_event(struct sock *sk, enum tcp_ca_event event)\n"
            "{\n"
            "\tstruct tcp_sock *tp = tcp_sk(sk);\n"
            "\tstruct bbr *bbr = bbr_ca(sk);\n"
            "\n"
            "\tif (unlikely(!bbr))\n"
            "\t\treturn;\n",
        ),
        (
            "static void bbr3_main(struct sock *sk, u32 ack, int flag,\n"
            "\t\t\t\t const struct rate_sample *rs)\n"
            "{\n"
            "\tstruct tcp_sock *tp = tcp_sk(sk);\n"
            "\t(void)tp;\n"
            "\tstruct bbr *bbr = bbr_ca(sk);\n",
            "static void bbr3_main(struct sock *sk, u32 ack, int flag,\n"
            "\t\t\t\t const struct rate_sample *rs)\n"
            "{\n"
            "\tstruct tcp_sock *tp = tcp_sk(sk);\n"
            "\tstruct bbr *bbr = bbr_ca(sk);\n"
            "\n"
            "\tif (unlikely(!bbr))\n"
            "\t\treturn;\n"
            "\t(void)tp;\n",
        ),
        (
            "static u32 bbr3_undo_cwnd(struct sock *sk)\n"
            "{\n"
            "\tstruct bbr *bbr = bbr_ca(sk);\n",
            "static u32 bbr3_undo_cwnd(struct sock *sk)\n"
            "{\n"
            "\tstruct bbr *bbr = bbr_ca(sk);\n"
            "\n"
            "\tif (unlikely(!bbr))\n"
            "\t\treturn max(tcp_snd_cwnd(tcp_sk(sk)), tcp_sk(sk)->prior_cwnd);\n",
        ),
        (
            "static u32 bbr3_ssthresh(struct sock *sk)\n"
            "{\n"
            "\tstruct bbr *bbr = bbr_ca(sk);\n",
            "static u32 bbr3_ssthresh(struct sock *sk)\n"
            "{\n"
            "\tstruct bbr *bbr = bbr_ca(sk);\n"
            "\n"
            "\tif (unlikely(!bbr))\n"
            "\t\treturn tcp_sk(sk)->snd_ssthresh;\n",
        ),
        (
            "static void bbr3_set_state(struct sock *sk, u8 new_state)\n"
            "{\n"
            "\tstruct tcp_sock *tp = tcp_sk(sk);\n"
            "\t(void)tp;\n"
            "\tstruct bbr *bbr = bbr_ca(sk);\n",
            "static void bbr3_set_state(struct sock *sk, u8 new_state)\n"
            "{\n"
            "\tstruct tcp_sock *tp = tcp_sk(sk);\n"
            "\tstruct bbr *bbr = bbr_ca(sk);\n"
            "\n"
            "\tif (unlikely(!bbr))\n"
            "\t\treturn;\n",
        ),
    ]
    for old, new in null_guards:
        if old not in src:
            raise SystemExit(f"ERROR: expected callback header not found in tcp_bbr3.c:\n{old}")
        src = src.replace(old, new, 1)

    # 5. Namespace struct bbr -> struct bbr3 to avoid DWARF/BTF struct name collision.
    src = re.sub(r"\bstruct bbr\b", "struct bbr3", src)

    # Sanity assertions
    for forbidden in ("BTF_KFUNCS_START", "tcp_bbr_check_kfunc_ids", "__bpf_kfunc", "GFP_KERNEL"):
        if forbidden in src:
            raise SystemExit(f"ERROR: forbidden token {forbidden!r} still present in tcp_bbr3.c")

    tcp_bbr3.write_text(src, encoding="utf-8")
    print(f"[+] Hardened {tcp_bbr3} (removed BTF kfunc collision, switched to GFP_ATOMIC + NULL guards)")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: enable_bbrv3_default.py <kernel/common>")

    common = pathlib.Path(sys.argv[1])
    fix_tcp_bbr3_c(common)

    kconfig = common / "net" / "ipv4" / "Kconfig"
    frag = common / "wild_defconfig.fragment"

    src = kconfig.read_text(encoding="utf-8")
    if "config TCP_CONG_BBR3" not in src:
        raise SystemExit(f"ERROR: config TCP_CONG_BBR3 not found in {kconfig}")

    if "config DEFAULT_BBR3" not in src:
        choice_anchor = '\tconfig DEFAULT_BBR\n\t\tbool "BBR" if TCP_CONG_BBR=y\n'
        choice_add = (
            choice_anchor
            + '\n\tconfig DEFAULT_BBR3\n\t\tbool "BBR3" if TCP_CONG_BBR3=y\n'
        )
        if choice_anchor not in src:
            raise SystemExit(f"ERROR: DEFAULT_BBR choice anchor not found in {kconfig}")
        src = src.replace(choice_anchor, choice_add, 1)

        str_anchor = '\tdefault "bbr" if DEFAULT_BBR\n'
        str_add = '\tdefault "bbr3" if DEFAULT_BBR3\n' + str_anchor
        if str_anchor not in src:
            raise SystemExit(f"ERROR: DEFAULT_TCP_CONG bbr anchor not found in {kconfig}")
        src = src.replace(str_anchor, str_add, 1)
        kconfig.write_text(src, encoding="utf-8")
        print(f"[+] Added DEFAULT_BBR3 choice to {kconfig}")

    lines = frag.read_text(encoding="utf-8").splitlines() if frag.is_file() else []
    out_lines: list[str] = []
    saw_bbr3 = False
    saw_def_bbr3 = False
    saw_def_str = False
    for line in lines:
        s = line.strip()
        if s == "CONFIG_DEFAULT_BBR=y":
            out_lines.append("CONFIG_DEFAULT_BBR3=y")
            saw_def_bbr3 = True
        elif s.startswith("CONFIG_DEFAULT_TCP_CONG="):
            out_lines.append('CONFIG_DEFAULT_TCP_CONG="bbr3"')
            saw_def_str = True
        elif s == "CONFIG_TCP_CONG_BBR3=y":
            out_lines.append(line)
            saw_bbr3 = True
        else:
            out_lines.append(line)

    out_lines.append("")
    out_lines.append("# --- bbrv3 ---")
    if not saw_bbr3:
        out_lines.append("CONFIG_TCP_CONG_BBR3=y")
    if not saw_def_bbr3:
        out_lines.append("CONFIG_DEFAULT_BBR3=y")
    if not saw_def_str:
        out_lines.append('CONFIG_DEFAULT_TCP_CONG="bbr3"')

    frag.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    print(f"[+] Configured BBRv3 as default TCP congestion control in {frag}")


if __name__ == "__main__":
    main()
