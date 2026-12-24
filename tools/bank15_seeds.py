#!/usr/bin/env python3
"""Emit function-entry seeds for a raw bank image.

Ghidra's Raw Binary loader creates no entry point, so a default headless run
reports zero functions.  SeedBank15.java needs an explicit list.  This script
derives one from the image with the in-house disassembler: every LCALL, ACALL
and AJMP target in the bank, plus any explicit `--extra` addresses (the driver
entry points under study).

Bank-relative by construction: one bank is one 64 KB address space.

Usage:
    python bank15_seeds.py 08_ghidra_banks/rp500_v20_bank15.bin \
        --extra B864 B86A BE00 BE24 BE4C BE73 BE97 BEB0 --out seeds.txt
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from d51 import disasm  # noqa: E402


def seeds_for(data, extra=()):
    seeds = {0x006B, 0x234E}          # the two targets of the header's LJMPs
    seeds.update(int(x, 16) for x in extra)
    for _a, _raw, text in disasm(data, 0, 0, len(data)):
        if text.startswith(("LCALL ", "ACALL ", "AJMP ")):
            try:
                seeds.add(int(text.split()[1], 16))
            except ValueError:
                pass
    return sorted(s for s in seeds if 0 <= s < len(data))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--extra", nargs="*", default=[])
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    path = args.image if os.path.isabs(args.image) else os.path.join(ROOT, args.image)
    data = open(path, "rb").read()
    seeds = seeds_for(data, args.extra)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        for s in seeds:
            f.write("%04X\n" % s)
    print("wrote %s: %d seeds" % (args.out, len(seeds)))


if __name__ == "__main__":
    main()
