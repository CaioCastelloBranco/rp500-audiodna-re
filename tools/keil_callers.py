#!/usr/bin/env python3
"""Product -> C51 runtime call map.

Joins the bank inventory (which stores callers per function) with the Keil
symbol table, and reports which *product* functions call the named runtime
routines.  Library-to-library edges are excluded so the result is the layer
above the runtime.

Usage:
    python keil_callers.py [--inventory ...] [--symbols ...] [--out ...]
"""
import argparse
import collections
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
INV = os.path.join(ROOT, "05_evidence", "2026-12-01_rp500_inventory.tsv")
SYM = os.path.join(ROOT, "05_evidence", "2026-12-01_keil_symbols.tsv")
OUT = os.path.join(ROOT, "05_evidence", "2026-12-01_keil_callers.tsv")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inventory", default=INV)
    ap.add_argument("--symbols", default=SYM)
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args()

    inv = [l.rstrip("\n").split("\t")
           for l in open(args.inventory, encoding="utf-8")][1:]
    sym = [l.rstrip("\n").split("\t")
           for l in open(args.symbols, encoding="utf-8")][1:]
    libmap = collections.defaultdict(dict)
    liboffs = collections.defaultdict(set)
    for r in sym:
        libmap[r[0]][r[2]] = r[3]
        liboffs[r[0]].add(r[2])

    edges = []
    for r in inv:
        bank, entry = r[0], r[1]
        if entry not in liboffs[bank]:
            continue
        name = libmap[bank][entry]
        for caller in r[10].split():
            if caller in liboffs[bank]:
                continue          # library-internal edge
            edges.append((bank, entry, name, caller))

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("bank\tlib_entry\tlib_name\tproduct_caller\n")
        for e in sorted(edges, key=lambda x: (int(x[0]), x[3], x[1])):
            fh.write("\t".join(e) + "\n")

    per_func = collections.defaultdict(set)
    for bank, _entry, name, caller in edges:
        per_func[(bank, caller)].add(name)
    by_lib = collections.Counter(e[2] for e in edges)

    print("product -> runtime call edges : %d" % len(edges))
    print("distinct product callers      : %d" % len(per_func))
    print("wrote %s" % args.out)
    print("\ntop product functions by number of distinct runtime calls:")
    for (bank, caller), names in sorted(per_func.items(),
                                        key=lambda kv: -len(kv[1]))[:12]:
        print("  b%-2s %s  %2d  %s" % (bank, caller, len(names),
                                       " ".join(sorted(names))))
    print("\ntop runtime routines by product callers:")
    for name, n in by_lib.most_common(10):
        print("  %-14s %d" % (name, n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
