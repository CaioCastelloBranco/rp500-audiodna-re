#!/usr/bin/env python3
"""Replace one bank's rows in an aggregated inventory with a fresh bank sweep.

The full 16-bank inventory is expensive to regenerate (it re-runs Ghidra for
every bank).  When one bank has been re-swept with a corrected parser, splice
that bank's rows back in here instead.

The sweep and the inventory must expose the same columns (they are both written
by `bank_sweep.py`).  Row order is preserved: the new rows take the position of
the first old row for that bank.

Usage:
    python splice_bank_sweep.py --inventory 05_evidence/2026-12-01_rp500_inventory.tsv \
                                --sweep b15_sweep.tsv --bank 15 \
                                [--out path]
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def read_tsv(path):
    with open(path, encoding="utf-8") as fh:
        header = fh.readline().rstrip("\n").split("\t")
        rows = [line.rstrip("\n").split("\t") for line in fh if line.strip()]
    return header, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inventory", required=True)
    ap.add_argument("--sweep", required=True)
    ap.add_argument("--bank", type=int, required=True)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    inv_header, inv_rows = read_tsv(args.inventory)
    sw_header, sw_rows = read_tsv(args.sweep)
    if inv_header != sw_header:
        print("REFUSING: column mismatch")
        print("  inventory: %s" % inv_header)
        print("  sweep    : %s" % sw_header)
        return 2

    bank_s = "%02d" % args.bank
    if any(r[0] != bank_s for r in sw_rows):
        print("REFUSING: sweep contains rows outside bank %s" % bank_s)
        return 2

    kept, insert_at = [], None
    for r in inv_rows:
        if r[0] == bank_s:
            if insert_at is None:
                insert_at = len(kept)
            continue
        kept.append(r)
    if insert_at is None:
        insert_at = len(kept)

    merged = kept[:insert_at] + sw_rows + kept[insert_at:]
    out = args.out or args.inventory
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\t".join(inv_header) + "\n")
        for r in merged:
            fh.write("\t".join(r) + "\n")

    print("bank %s: %d old rows -> %d fresh rows" % (bank_s, len(inv_rows) - len(kept), len(sw_rows)))
    print("total rows: %d -> %d" % (len(inv_rows), len(merged)))
    print("wrote %s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
