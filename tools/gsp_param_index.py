#!/usr/bin/env python3
"""Extract the GSP1101 parameter index table.

Bank 8 carries a 2-byte pointer table at 0xE8EC, one entry per parameter, in
index order; each pointer targets a NUL-terminated name in the block that starts
at 0xD800.  The table ends when a pointer leaves the name pool.

Usage:
    python gsp_param_index.py [--image c63_flat.bin] [--out params_index.tsv]
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BANK = 0x10000
TABLE = 0xE8EC
POOL = (0xD800, 0xEB00)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", default="c63_flat.bin")
    ap.add_argument("--out", default=os.path.join(
        ROOT, "05_evidence", "2026-12-01_gsp_param_index.tsv"))
    args = ap.parse_args()

    data = open(args.image, "rb").read()
    b = data[8 * BANK:9 * BANK]

    def name(p):
        if not (POOL[0] <= p < POOL[1]):
            return None
        end = b.find(b"\x00", p)
        if end < 0:
            return None
        try:
            s = b[p:end].decode("ascii")
        except UnicodeDecodeError:
            return None
        if not (2 <= len(s) <= 40) or any(not (32 <= ord(c) < 127) for c in s):
            return None
        return s

    rows, off = [], TABLE
    while off + 1 < len(b):
        p = (b[off] << 8) | b[off + 1]
        s = name(p)
        if not s:
            break
        rows.append((len(rows), p, s))
        off += 2

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("index\tname_ptr\tname\n")
        for i, p, s in rows:
            fh.write("%d\t%04X\t%s\n" % (i, p, s))

    print("table 0x%04X: %d parameters, ends 0x%04X" % (TABLE, len(rows), off))
    for want in ("CAB_TYPE", "CAB_EN_XLR_LPF", "EQ_ONBY", "EQ_HIGH_FREQ"):
        for i, p, s in rows:
            if s == want:
                print("  %-16s index %d" % (s, i))
    print("wrote %s" % args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
