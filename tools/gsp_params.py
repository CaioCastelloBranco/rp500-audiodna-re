#!/usr/bin/env python3
"""Extract the GSP1101 parameter-name table.

The parameter dictionary is a block of uppercase, underscore-separated names in
bank 8 (C63), starting at 0xD800 and covering the whole signal chain.  The order
is the parameter order; offsets are where each name begins.

Usage:
    python gsp_params.py [--image c63_flat.bin] [--bank 8] [--lo D800] [--hi EA00]
                          [--out params.tsv]
"""
import argparse
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BANK = 0x10000
TOKEN = re.compile(rb"[A-Z][A-Z0-9_]{2,30}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", default="c63_flat.bin")
    ap.add_argument("--bank", type=int, default=8)
    ap.add_argument("--lo", default="D800")
    ap.add_argument("--hi", default="EA00")
    ap.add_argument("--out", default=os.path.join(
        ROOT, "05_evidence", "2026-12-01_gsp_params.tsv"))
    args = ap.parse_args()

    data = open(args.image, "rb").read()
    lo, hi = int(args.lo, 16), int(args.hi, 16)
    b = data[args.bank * BANK:(args.bank + 1) * BANK]
    rows = []
    for m in TOKEN.finditer(b[lo:hi]):
        s = m.group().decode("ascii")
        if s.endswith("_") or "__" in s:
            continue
        rows.append((args.bank, lo + m.start(), s))

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("bank\toffset\tname\n")
        for bank, off, s in rows:
            fh.write("%d\t%04X\t%s\n" % (bank, off, s))

    print("bank %d 0x%04X-0x%04X: %d names" % (args.bank, lo, hi, len(rows)))
    for bank, off, s in rows:
        print("  %04X  %s" % (off, s))
    print("wrote %s" % args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
