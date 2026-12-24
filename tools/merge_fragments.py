#!/usr/bin/env python3
"""Cluster block entries into logical functions.

The inventory seeds a function at every call and jump target, so a routine that
the compiler split into flow blocks appears as several entries.  Where a block
does not end in a terminator (the "fragment" flag), control falls through to the
block that starts at the next address.  Chaining those edges recovers the
logical routine without touching the Ghidra database.

Reads the per-bank audit logs written by bank_inventory.py (or any
AuditFunctions.java output) and writes one row per logical function.

Usage:
    python merge_fragments.py [--logs DIR] [--out file.tsv]
"""
import argparse
import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import bank_audit as A  # noqa: E402

TERMINATORS = A.TERMINATORS


def bank_of(path):
    # rp500_v20_bank05_inventory.log / rp500_v20_05_inventory.log
    stem = os.path.basename(path)
    for tok in stem.replace(".", "_").split("_"):
        if tok.isdigit() and len(tok) <= 2:
            return int(tok)
    return None


def cluster(funcs):
    """Union entries whose block falls through into another entry."""
    by_entry = funcs
    parent = {e: e for e in funcs}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    edges = 0
    for e, f in by_entry.items():
        if not f["ranges"] or not f["ninsns"]:
            continue
        if f["last"] in TERMINATORS:
            continue
        end = max(hi for _lo, hi in f["ranges"]) + 1
        if end in by_entry:                 # falls through into a known entry
            union(e, end)
            edges += 1

    groups = {}
    for e in by_entry:
        groups.setdefault(find(e), []).append(e)
    return groups, edges


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--logs", default=os.path.join(
        os.environ.get("TEMP", ""), "opencode"))
    ap.add_argument("--pattern", default="rp500_v20_*_inventory.log")
    ap.add_argument("--out", default=os.path.join(
        ROOT, "05_evidence", "2026-12-01_logical_functions.tsv"))
    args = ap.parse_args()

    paths = sorted(glob.glob(os.path.join(args.logs, args.pattern)))
    if not paths:
        print("no logs matching %s in %s" % (args.pattern, args.logs))
        return 1

    rows = []
    total_entries = total_logical = total_edges = 0
    for path in paths:
        bank = bank_of(path)
        funcs, _ = A.parse(path)
        if not funcs or bank is None:
            continue
        groups, edges = cluster(funcs)
        total_entries += len(funcs)
        total_logical += len(groups)
        total_edges += edges
        for root, members in sorted(groups.items()):
            size = sum(funcs[m]["size"] for m in members)
            root_end = max(hi for _lo, hi in funcs[root]["ranges"]) if funcs[root]["ranges"] else 0
            rows.append((bank, "%04X" % root, len(members), size,
                         "%04X" % root_end, funcs[root]["last"],
                         " ".join("%04X" % m for m in sorted(members))))
        print("bank %02d: %4d entries -> %4d logical functions (%d fall-through edges)"
              % (bank, len(funcs), len(groups), edges))

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("bank\troot\tmembers\tsize\tend\tlast\tmember_entries\n")
        for r in rows:
            fh.write("\t".join(str(x) for x in r) + "\n")

    print("\ntotal: %d entries -> %d logical functions (%d edges)"
          % (total_entries, total_logical, total_edges))
    if total_entries == 0:
        print("no functions parsed - check the log pattern and paths")
        return 1
    print("reduction: %.1f%%" % (100.0 * (1 - total_logical / total_entries)))
    print("wrote %s" % args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
