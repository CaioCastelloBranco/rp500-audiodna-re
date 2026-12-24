#!/usr/bin/env python3
"""Compare two bank inventories by instruction-body hash.

Identical routines produce identical instruction bytes regardless of which
product image they live in, so the body hash from AuditFunctions.java is a
product-independent fingerprint.  This reports shared vs unique code between
two images and names the shared routines when one side has Keil symbols.

Usage:
    python cross_image.py a_inventory.tsv b_inventory.tsv
"""
import argparse
import collections
import os
import sys


def load(path):
    rows = [l.rstrip("\n").split("\t")
            for l in open(path, encoding="utf-8").readlines()[1:]]
    out = []
    for r in rows:
        if len(r) < 10:
            continue
        out.append({"bank": r[0], "entry": r[1], "name": r[2],
                    "size": r[3], "hash": r[8], "flags": r[9]})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--min-size", type=int, default=8,
                    help="ignore bodies smaller than this (noise)")
    ap.add_argument("--out", help="write shared bodies (hash, size, both locations, name)")
    args = ap.parse_args()

    A, B = load(args.a), load(args.b)
    ha = collections.defaultdict(list)
    hb = collections.defaultdict(list)
    for r in A:
        if int(r["size"]) >= args.min_size:
            ha[r["hash"]].append(r)
    for r in B:
        if int(r["size"]) >= args.min_size:
            hb[r["hash"]].append(r)

    shared = set(ha) & set(hb)
    print("A: %s  (%d rows, %d distinct bodies)" %
          (os.path.basename(args.a), len(A), len(ha)))
    print("B: %s  (%d rows, %d distinct bodies)" %
          (os.path.basename(args.b), len(B), len(hb)))
    print("shared bodies: %d" % len(shared))
    print("A-only bodies: %d   B-only bodies: %d"
          % (len(set(ha) - set(hb)), len(set(hb) - set(ha))))
    print("share of A: %.1f%%   of B: %.1f%%"
          % (100.0 * len(shared) / max(1, len(ha)),
             100.0 * len(shared) / max(1, len(hb))))

    named = collections.Counter()
    for h in shared:
        for r in ha[h] + hb[h]:
            if not r["name"].startswith("FUN_CODE_"):
                named[r["name"]] += 1
    print("\nshared routines carrying a Keil name (top 15):")
    for n, c in named.most_common(15):
        print("  %-16s %d" % (n, c))

    if args.out:
        rows = []
        for h in shared:
            a = ha[h][0]
            b = hb[h][0]
            label = a["name"] if not a["name"].startswith("FUN_CODE_") else b["name"]
            rows.append((int(a["size"]), h, "b%s:%s" % (a["bank"], a["entry"]),
                         "b%s:%s" % (b["bank"], b["entry"]), label))
        rows.sort(reverse=True)
        with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("size\thash\ta_location\tb_location\tname\n")
            for r in rows:
                fh.write("\t".join(str(x) for x in r) + "\n")
        unnamed = sum(1 for r in rows if r[4].startswith("FUN_CODE_"))
        print("\nshared bodies: %d (%d named, %d unnamed) -> %s"
              % (len(rows), len(rows) - unnamed, unnamed, args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
