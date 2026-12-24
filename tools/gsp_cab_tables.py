#!/usr/bin/env python3
"""Extract the GSP1101 cabinet label tables.

The cab menus are pointer tables into string blocks.  Each entry is a 16-bit
big-endian pointer to a NUL-terminated ASCII label.

Tables found in C63 (corrected extraction, bodies at k*0x10008):

  bank 11 0xEC3D  32 entries  internal names  (GBSN1X12 ... DIRECT, USER 1..10)
  bank  5 0x6FF1  20 entries  display subset
  bank  5 0x7021  32 entries  display names   (CHAMP 1X8 ... USER 1..10)

Usage:
    python gsp_cab_tables.py [--image c63_flat.bin] [--out tables.tsv]
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BANK = 0x10000
TABLES = [
    ("internal", 11, 0xEC3D, 0xD800, 0xDB00),
    ("display_subset", 5, 0x6FF1, 0x4500, 0x4800),
    ("display", 5, 0x7021, 0x4500, 0x4800),
]


def string_at(data, bank, off):
    b = data[bank * BANK:(bank + 1) * BANK]
    if off >= len(b):
        return None
    end = b.find(b"\x00", off)
    if end < 0 or not (2 <= end - off <= 40):
        return None
    try:
        s = b[off:end].decode("ascii")
    except UnicodeDecodeError:
        return None
    return s if all(32 <= ord(c) < 127 for c in s) else None


def table(data, bank, start, lo, hi):
    b = data[bank * BANK:(bank + 1) * BANK]
    out, off = [], start
    while off + 1 < len(b):
        p = (b[off] << 8) | b[off + 1]
        if not (lo <= p <= hi):
            break
        s = string_at(data, bank, p)
        if not s:
            break
        out.append((bank, p, s))
        off += 2
    return out


def best_table(data, bank, start, lo, hi, window=24):
    """The seeded start may be a few bytes late; pick the alignment that
    yields the longest valid pointer run within a small window."""
    best = []
    for delta in range(-window, 3):
        s = start + delta
        if s < 0 or (s & 1) != (start & 1):
            continue
        t = table(data, bank, s, lo, hi)
        if len(t) > len(best):
            best = t
            best_start = s
    return best, best_start


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", default="c63_flat.bin")
    ap.add_argument("--out", default=os.path.join(
        ROOT, "05_evidence", "2026-12-01_gsp_cab_tables.tsv"))
    args = ap.parse_args()

    data = open(args.image, "rb").read()
    rows = []
    for label, bank, start, lo, hi in TABLES:
        entries, real_start = best_table(data, bank, start, lo, hi)
        print("%-15s b%02d:%04X  %d entries" % (label, bank, real_start, len(entries)))
        for b, p, s in entries:
            rows.append((label, b, "%04X" % p, s))
            print("   b%02d:%04X  %s" % (b, p, s))

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("table\tbank\toffset\tname\n")
        for r in rows:
            fh.write("%s\t%d\t%s\t%s\n" % r)
    print("wrote %s (%d rows)" % (args.out, len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
