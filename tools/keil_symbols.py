#!/usr/bin/env python3
"""Convert an `at51 libfind --json` result into a per-bank symbol table.

The RP500 images are flat 16 x 64 KB, so a flat location maps to
(bank, offset) directly.  Multiple names can share one location (the C51
library carries version-suffixed aliases such as ?C?FPSUB and ?C?FPSUB517);
one canonical name is kept and the aliases are recorded.

Usage:
    python keil_symbols.py <libfind.json> [--out 05_evidence/...tsv]
                           [--inventory 05_evidence/...inventory.tsv]
"""
import argparse
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BANK = 0x10000
# Reference-only pseudo symbols: they mark a reference, not the routine itself.
PSEUDO = {"MAIN", "?C_START"}


def read_json(path):
    raw = open(path, "rb").read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return json.loads(raw.decode("utf-16"))
    if b"\x00" in raw[:200]:
        return json.loads(raw.decode("utf-16-le", errors="replace"))
    return json.loads(raw.decode("utf-8", errors="replace"))


def canonical(names):
    """Prefer the shortest name; the longer ones are version suffixes."""
    if len(names) == 1:
        return names[0], []
    names = sorted(names, key=len)
    best = names[0]
    aliases = [n for n in names[1:] if n.startswith(best)]
    others = [n for n in names[1:] if n not in aliases]
    return best, aliases + others


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("json")
    ap.add_argument("--out", default=os.path.join(
        ROOT, "05_evidence", "2026-12-01_keil_symbols.tsv"))
    ap.add_argument("--inventory", default=os.path.join(
        ROOT, "05_evidence", "2026-12-01_rp500_inventory.tsv"))
    args = ap.parse_args()

    entries = read_json(args.json)
    by_loc = collections.defaultdict(list)
    for e in entries:
        if e.get("name") in PSEUDO:
            continue
        if e.get("goodness") == "RefOnly":
            continue
        by_loc[e["location"]].append(e)

    rows = []
    for loc in sorted(by_loc):
        items = by_loc[loc]
        names = [i["name"] for i in items]
        name, aliases = canonical(names)
        desc = next((i.get("description") for i in items if i.get("description")), "")
        rows.append((loc // BANK, loc % BANK, "%04X" % (loc % BANK), name,
                     " ".join(aliases), desc, items[0].get("goodness", "")))

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("bank\toffset\toffset_hex\tname\taliases\tdescription\tgoodness\n")
        for r in rows:
            fh.write("\t".join(str(x) for x in r) + "\n")

    print("symbols: %d unique locations, %d banks" %
          (len(rows), len({r[0] for r in rows})))
    print("wrote %s" % args.out)

    if os.path.exists(args.inventory):
        inv = {}
        with open(args.inventory, encoding="utf-8") as fh:
            next(fh)
            for line in fh:
                p = line.rstrip("\n").split("\t")
                inv[(int(p[0]), int(p[1], 16))] = p[2]
        hit = sum(1 for r in rows if (r[0], r[1]) in inv)
        clean = sum(1 for line in open(args.inventory, encoding="utf-8").readlines()[1:]
                    if "BADEND" not in line.split("\t")[9] and "EMPTY" not in line.split("\t")[9])
        print("covered by the inventory : %d / %d symbol locations" % (hit, len(rows)))
        print("share of clean functions : %.1f%% (%d / %d)"
              % (100.0 * hit / clean, hit, clean))

    per_bank = collections.Counter(r[0] for r in rows)
    print("per bank: " + ", ".join("b%d=%d" % (b, per_bank[b])
                                   for b in sorted(per_bank)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
