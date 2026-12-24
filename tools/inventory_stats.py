#!/usr/bin/env python3
"""Aggregate statistics for the bank inventory.

Reads 05_evidence/2026-12-01_rp500_inventory.tsv and reports the precision
picture: how many rows are terminating functions, how many are fragments
created by seeding, duplicates, and per-bank clean counts.

Usage:
    python inventory_stats.py [path.tsv]
"""
import collections
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT = os.path.join(ROOT, "05_evidence", "2026-12-01_rp500_inventory.tsv")


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT
    rows = [l.rstrip("\n").split("\t")
            for l in open(path, encoding="utf-8")][1:]
    n = len(rows)
    badend = sum("BADEND" in r[9] for r in rows)
    empty = sum("EMPTY" in r[9] for r in rows)
    multi = sum("MULTI" in r[9] for r in rows)
    dupm = sum("DUP" in r[9] for r in rows)
    hashes = collections.Counter(r[8] for r in rows)

    print("rows                : %d" % n)
    print("clean (terminating) : %d" % (n - badend - empty))
    print("fragments (no end)  : %d" % badend)
    print("empty bodies        : %d" % empty)
    print("multi-range bodies  : %d" % multi)
    print("duplicate members   : %d" % dupm)
    print("distinct bodies     : %d" % len(hashes))
    groups = sum(1 for c in hashes.values() if c > 1)
    print("duplicate groups    : %d" % groups)

    print("\nper bank: rows / clean")
    by = collections.defaultdict(lambda: [0, 0])
    for r in rows:
        by[r[0]][0] += 1
        if "BADEND" not in r[9] and "EMPTY" not in r[9]:
            by[r[0]][1] += 1
    for b in sorted(by, key=int):
        print("  b%-2s %4d / %4d" % (b, by[b][0], by[b][1]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
