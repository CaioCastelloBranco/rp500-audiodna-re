#!/usr/bin/env python3
"""Structural audit of the Ghidra function tables.

Reads the output of ghidra_scripts/AuditFunctions.java and reports the things
that make a seeded inventory an upper bound:

  * overlaps     - another function's entry lies inside this function's range
  * multi-range  - non-contiguous body (thunk / joined flow blocks)
  * duplicates   - byte-identical bodies (replicated platform code)
  * bad endings  - body does not end in a return or an unconditional transfer
  * suspicious   - zero instructions, or first byte is not decodable

Usage:
    python bank_audit.py <audit.log>...
    python bank_audit.py --out 05_evidence/x.tsv <logs...>
"""
import argparse
import os
import re
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

TERMINATORS = {"RET", "RETI", "LJMP", "SJMP", "AJMP", "JMP"}


def read_text(path):
    raw = open(path, "rb").read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    if b"\x00" in raw[:400]:
        return raw.decode("utf-16-le", errors="replace")
    return raw.decode("utf-8", errors="replace")


def addr(s):
    return int(s.split(":")[-1], 16)


def parse(path):
    funcs = {}
    order = []
    for line in read_text(path).splitlines():
        if "AuditFunctions.java> " in line:
            body = line.split("AuditFunctions.java> ", 1)[1]
            if not body.startswith("F\t"):
                continue
            parts = body.replace(" (GhidraScript)", "").split("\t")
            # F entry name size nranges ninsns first last hash
            entry = addr(parts[1])
            funcs[entry] = {
                "name": parts[2], "size": int(parts[3]),
                "nranges": int(parts[4]), "ninsns": int(parts[5]),
                "first": parts[6], "last": parts[7], "hash": parts[8],
                "ranges": [],
            }
            order.append(entry)
        elif line.startswith("R\t"):
            parts = line.replace(" (GhidraScript)", "").split("\t")
            if len(parts) < 4:
                continue
            entry = addr(parts[1])
            if entry in funcs:
                funcs[entry]["ranges"].append((addr(parts[2]), addr(parts[3])))
    return funcs, order


def audit(funcs):
    entries = set(funcs)
    overlaps = defaultdict(list)
    for e, f in funcs.items():
        for lo, hi in f["ranges"]:
            for other in entries:
                if other != e and lo <= other <= hi:
                    overlaps[e].append(other)
    dup = defaultdict(list)
    for e, f in funcs.items():
        if f["ninsns"] > 2:
            dup[f["hash"]].append(e)
    return overlaps, {h: sorted(v) for h, v in dup.items() if len(v) > 1}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("logs", nargs="+")
    ap.add_argument("--out")
    ap.add_argument("--label", default="")
    args = ap.parse_args()

    total = 0
    rows = []
    for path in args.logs:
        funcs, _order = parse(path)
        if not funcs:
            print("no functions in %s" % path)
            continue
        overlaps, dups = audit(funcs)
        total += len(funcs)
        multi = [e for e, f in funcs.items() if f["nranges"] > 1]
        bad_end = [e for e, f in funcs.items()
                   if f["ninsns"] and f["last"] not in TERMINATORS]
        empty = [e for e, f in funcs.items() if f["ninsns"] == 0]
        print("%s: %d functions | overlaps=%d multi-range=%d dup-groups=%d "
              "bad-end=%d empty=%d"
              % (os.path.basename(path), len(funcs), len(overlaps), len(multi),
                 len(dups), len(bad_end), len(empty)))
        for e in sorted(overlaps)[:8]:
            print("   overlap %04X contains entries %s"
                  % (e, " ".join("%04X" % x for x in sorted(overlaps[e])[:6])))
        for h, members in sorted(dups.items(), key=lambda kv: -len(kv[1]))[:5]:
            print("   dup x%d %s" % (len(members),
                                     " ".join("%04X" % m for m in members[:8])))
        for e, f in funcs.items():
            flags = []
            if e in overlaps:
                flags.append("OVERLAP")
            if f["nranges"] > 1:
                flags.append("MULTI")
            if f["hash"] in dups:
                flags.append("DUP")
            if f["ninsns"] == 0:
                flags.append("EMPTY")
            elif f["last"] not in TERMINATORS:
                flags.append("BADEND")
            rows.append((args.label or os.path.basename(path), e, f["name"],
                         f["size"], f["nranges"], f["ninsns"], f["first"],
                         f["last"], f["hash"], ",".join(flags)))

    print("\ntotal functions: %d" % total)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("source\tentry\tname\tsize\tnranges\tninsns\tfirst\tlast\t"
                     "hash\tflags\n")
            for r in rows:
                fh.write("\t".join(str(x) for x in r) + "\n")
        print("wrote %s: %d rows" % (args.out, len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
