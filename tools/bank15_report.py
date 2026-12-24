#!/usr/bin/env python3
"""Turn the Ghidra bank-15 dump into tables.

Input is the stdout of `04_analysis_scripts/ghidra_scripts/DumpBank15.java`
(run through analyzeHeadless), which prints F/C/I records for every function.

Outputs (TSV, one row per function):
  entry  name  size  callers  dsp_reads  dsp_writes  e000_cmds  other_xdata

and a per-access table:
  function  address  dptr  direction  dptr_set_at  value_loaded

The DPTR association is reconstructed here because MOVX @DPTR hides the
destination from Ghidra's reference manager.  It is intra-function only: a
callee that inherits DPTR from its caller will show up without an address.

Usage:
    python bank15_report.py <dump.log> [--outdir 05_evidence] [--prefix name]
"""
import argparse
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

DSP_LO, DSP_HI = 0xD000, 0xDFFF
CMD_LO, CMD_HI = 0xE000, 0xE8FF


def _read_text(path):
    raw = open(path, "rb").read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    if b"\x00" in raw[:400]:
        return raw.decode("utf-16-le", errors="replace")
    return raw.decode("utf-8", errors="replace")


def parse_log(path):
    funcs = {}
    callers = defaultdict(set)
    order = []
    for line in _read_text(path).splitlines():
        if "DumpBank15.java> " not in line:
            continue
        body = line.split("DumpBank15.java> ", 1)[1].rstrip("\n")
        body = body.replace(" (GhidraScript)", "")
        parts = body.split("\t")
        kind = parts[0]
        if kind == "F" and len(parts) >= 4:
            entry = int(parts[1].replace("CODE:", ""), 16)
            funcs[entry] = {"name": parts[2], "size": int(parts[3]),
                            "insns": [], "callers": set()}
            order.append(entry)
        elif kind == "C" and len(parts) >= 4:
            entry = int(parts[1].replace("CODE:", ""), 16)
            caller = int(parts[2].replace("CODE:", ""), 16)
            callers[entry].add(caller)
        elif kind == "I" and len(parts) >= 5:
            entry = int(parts[1].replace("CODE:", ""), 16)
            if entry in funcs:
                funcs[entry]["insns"].append({
                    "addr": int(parts[2].replace("CODE:", ""), 16),
                    "mn": parts[3],
                    "ops": parts[4],
                })
    for e, cs in callers.items():
        if e in funcs:
            funcs[e]["callers"] = cs
    return funcs, order


def analyse(funcs):
    accesses = []
    for entry, f in funcs.items():
        dptr = None
        dptr_at = None
        last_a = None
        for ins in f["insns"]:
            mn, ops = ins["mn"], ins["ops"]
            if mn == "MOV" and ops.startswith("DPTR") and "#0x" in ops:
                try:
                    dptr = int(ops.split("#0x", 1)[1].split()[0].rstrip(","), 16)
                    dptr_at = ins["addr"]
                except ValueError:
                    dptr = None
            elif mn in ("INC", "DEC") and ops.strip().startswith("DPTR"):
                if dptr is not None:
                    dptr += 1 if mn == "INC" else -1
            elif mn == "MOV" and ops.strip().startswith("DPTR"):
                dptr = None
                dptr_at = None
            elif mn == "MOV" and (ops.strip().startswith("DPL")
                                  or ops.strip().startswith("DPH")):
                # MOV DPL/DPH,... rebuilds the pointer from a register or the
                # accumulator.  The old constant is dead from here on; without
                # this the next MOVX is attributed to the last constant DPTR
                # (the stale-DPTR artefact).
                dptr = None
                dptr_at = None
            elif mn == "MOV" and ops.startswith("A") and "#0x" in ops:
                try:
                    last_a = int(ops.split("#0x", 1)[1].split()[0].rstrip(","), 16)
                except ValueError:
                    last_a = None
            elif mn == "MOVX" and "DPTR" in ops:
                direction = "W" if ops.replace(" ", "").startswith("@DPTR") else "R"
                accesses.append({
                    "func": entry, "addr": ins["addr"], "dptr": dptr,
                    "dir": direction, "dptr_at": dptr_at, "a": last_a,
                })
            elif mn in ("CALL", "LCALL", "ACALL"):
                last_a = None
        f["accesses"] = [a for a in accesses if a["func"] == entry]
    return accesses


def classify(dptr):
    if dptr is None:
        return "?"
    if DSP_LO <= dptr <= DSP_HI:
        return "dsp"
    if CMD_LO <= dptr <= CMD_HI:
        return "cmd"
    return "xdata"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--outdir", default=os.path.join(ROOT, "05_evidence"))
    ap.add_argument("--prefix", default="2026-12-01_bank15")
    args = ap.parse_args()

    funcs, order = parse_log(args.log)
    accesses = analyse(funcs)
    if not funcs:
        print("no functions parsed from %s" % args.log)
        return 1

    os.makedirs(args.outdir, exist_ok=True)
    fpath = os.path.join(args.outdir, args.prefix + "_functions.tsv")
    apath = os.path.join(args.outdir, args.prefix + "_dsp_access.tsv")

    rows = []
    for e in sorted(funcs):
        f = funcs[e]
        dsp_r = sorted({a["dptr"] for a in f["accesses"]
                        if classify(a["dptr"]) == "dsp" and a["dir"] == "R"})
        dsp_w = sorted({a["dptr"] for a in f["accesses"]
                        if classify(a["dptr"]) == "dsp" and a["dir"] == "W"})
        cmds = sorted({a["dptr"] for a in f["accesses"]
                       if classify(a["dptr"]) == "cmd" and a["dir"] == "W"})
        other = sorted({a["dptr"] for a in f["accesses"]
                        if classify(a["dptr"]) == "xdata"})
        rows.append((e, f["name"], f["size"], len(f["callers"]),
                     " ".join("%04X" % c for c in sorted(f["callers"])),
                     " ".join("%04X" % x for x in dsp_r),
                     " ".join("%04X" % x for x in dsp_w),
                     " ".join("%04X" % x for x in cmds),
                     " ".join("%04X" % x for x in other)))

    with open(fpath, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("entry\tname\tsize\tcallers_n\tcallers\tdsp_reads\tdsp_writes\t"
                 "e000_writes\tother_xdata\n")
        for r in rows:
            fh.write("\t".join(str(x) for x in r) + "\n")

    with open(apath, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("function\taddress\tdptr\tdirection\tdptr_set_at\tvalue_loaded\n")
        for a in sorted(accesses, key=lambda x: (x["func"], x["addr"])):
            fh.write("%04X\t%04X\t%s\t%s\t%s\t%s\n" % (
                a["func"], a["addr"],
                "?" if a["dptr"] is None else "%04X" % a["dptr"],
                a["dir"],
                "-" if a["dptr_at"] is None else "%04X" % a["dptr_at"],
                "-" if a["a"] is None else "%02X" % a["a"]))

    n_dsp = sum(1 for r in rows if r[5] or r[6])
    print("functions        : %d" % len(rows))
    print("with DSP access  : %d" % n_dsp)
    print("movx accesses    : %d" % len(accesses))
    print("wrote %s" % fpath)
    print("wrote %s" % apath)

    print("\n== functions touching the DSP window, bank 15 ==")
    for r in rows:
        if r[5] or r[6] or r[7]:
            print("  %04X %-16s size=%-5d reads=%-18s writes=%-18s cmd=%s" % (
                r[0], r[1], r[2], r[5] or "-", r[6] or "-", r[7] or "-"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
