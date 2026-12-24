#!/usr/bin/env python3
"""Authoritative per-bank inventory: audit + dump from the same program state.

Runs AuditFunctions.java and DumpBank15.java in a single headless invocation so
both see exactly the same function set, then cross-checks the two entries.  This
exists because the first sweep's table wrote the entry column in decimal while
every other table used hex, which produced plausible-looking but wrong offsets.

Output rows:
  bank entry name size nranges ninsns first last hash flags callers
       dsp_reads dsp_writes e000_writes other_xdata

Usage:
    python bank_inventory.py --banks 0-15
"""
import argparse
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import bank15_report as R          # noqa: E402
import bank_audit as A             # noqa: E402
from bank_sweep import parse_banks  # noqa: E402

from ghidra_env import analyze_headless  # noqa: E402
GHIDRA = analyze_headless()
PROJECT = os.environ.get("GHIDRA_PROJECT_DIR") or os.path.join(ROOT, "ghidra_proj")
PROJECT_NAME = os.environ.get("GHIDRA_PROJECT_NAME") or "RP500"
SCRIPT_PATH = os.path.join(HERE, "ghidra_scripts")
BANK = 0x10000
TMP = os.path.join(os.environ.get("TEMP", tempfile.gettempdir()), "opencode")


def run(args, logpath):
    with open(logpath, "wb") as fh:
        p = subprocess.run(args, stdout=fh, stderr=subprocess.STDOUT, timeout=3600)
    return p.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", default="rp500_v20.bin")
    ap.add_argument("--banks", default="0-15")
    ap.add_argument("--out", default=os.path.join(
        ROOT, "05_evidence", "2026-12-01_rp500_inventory.tsv"))
    args = ap.parse_args()

    stem = os.path.splitext(os.path.basename(args.image))[0]
    os.makedirs(TMP, exist_ok=True)
    rows = []
    summary = []

    for bank in parse_banks(args.banks):
        slice_name = "%s_bank%02d.bin" % (stem, bank)
        log = os.path.join(TMP, "%s_%02d_inventory.log" % (stem, bank))
        common = [GHIDRA, PROJECT, PROJECT_NAME, "-scriptPath", SCRIPT_PATH]
        rc = run(["cmd", "/c", "call"] + common + [
            "-process", slice_name, "-noanalysis",
            "-postScript", "AuditFunctions.java",
            "-postScript", "DumpBank15.java"], log)

        funcs, _ = R.parse_log(log)
        R.analyse(funcs)
        audit, _ = A.parse(log)
        dump_entries = set(funcs)
        audit_entries = set(audit)
        same = dump_entries == audit_entries

        overlaps, dups = A.audit(audit)
        multi = {e for e, f in audit.items() if f["nranges"] > 1}
        badend = {e for e, f in audit.items()
                  if f["ninsns"] and f["last"] not in A.TERMINATORS}
        empty = {e for e, f in audit.items() if f["ninsns"] == 0}
        dup_members = {m for v in dups.values() for m in v}

        for e in sorted(audit):
            a = audit[e]
            f = funcs.get(e, {"callers": set(), "accesses": []})
            dsp_r = sorted({x["dptr"] for x in f["accesses"]
                            if R.classify(x["dptr"]) == "dsp" and x["dir"] == "R"})
            dsp_w = sorted({x["dptr"] for x in f["accesses"]
                            if R.classify(x["dptr"]) == "dsp" and x["dir"] == "W"})
            cmds = sorted({x["dptr"] for x in f["accesses"]
                           if R.classify(x["dptr"]) == "cmd" and x["dir"] == "W"})
            other = sorted({x["dptr"] for x in f["accesses"]
                            if R.classify(x["dptr"]) == "xdata"})
            flags = []
            if e in overlaps:
                flags.append("OVERLAP")
            if e in multi:
                flags.append("MULTI")
            if e in dup_members:
                flags.append("DUP")
            if e in empty:
                flags.append("EMPTY")
            elif e in badend:
                flags.append("BADEND")
            rows.append((bank, "%04X" % e, a["name"], a["size"], a["nranges"],
                         a["ninsns"], a["first"], a["last"], a["hash"],
                         ",".join(flags),
                         " ".join("%04X" % c for c in sorted(f["callers"])),
                         " ".join("%04X" % x for x in dsp_r),
                         " ".join("%04X" % x for x in dsp_w),
                         " ".join("%04X" % x for x in cmds),
                         " ".join("%04X" % x for x in other)))
        summary.append((bank, len(audit), len(funcs), same, len(overlaps),
                        len(multi), len(badend), len(dups)))
        print("bank %02d: audit=%4d dump=%4d same=%s overlaps=%d multi=%d "
              "badend=%4d dup-groups=%d%s"
              % (bank, len(audit), len(funcs), same, len(overlaps), len(multi),
                 len(badend), len(dups), "" if same else "  <-- MISMATCH"))

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("bank\tentry\tname\tsize\tnranges\tninsns\tfirst\tlast\thash\t"
                 "flags\tcallers\tdsp_reads\tdsp_writes\te000_writes\t"
                 "other_xdata\n")
        for r in rows:
            fh.write("\t".join(str(x) for x in r) + "\n")
    print("\nwrote %s: %d rows" % (args.out, len(rows)))
    total = sum(s[1] for s in summary)
    same = all(s[3] for s in summary)
    print("total functions: %d | dump/audit agreement: %s | duplicated bodies: "
          "%d groups" % (total, same, sum(s[7] for s in summary)))
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
