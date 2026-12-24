#!/usr/bin/env python3
"""Sweep every 8051 bank of an image through the Ghidra pipeline.

For each bank:
  1. cut the 64 KB slice into 08_ghidra_banks/ (if missing)
  2. derive entry seeds with d51 (Ghidra's raw loader finds none)
  3. import + seed + analyze in the RP500 project (overwrite = reproducible)
  4. dump functions/instructions with DumpBank15.java
  5. parse the dump into function and DSP-access rows

Then write one aggregated table with a `bank` column.

Usage:
    python bank_sweep.py --banks 0-15 --image rp500_v20.bin
    python bank_sweep.py --banks 0,14 --image rp500_v20.bin --keep-logs
"""
import argparse
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import bank15_report as R  # noqa: E402
from bank15_seeds import seeds_for  # noqa: E402

from ghidra_env import analyze_headless  # noqa: E402
GHIDRA = analyze_headless()
PROJECT = os.environ.get("GHIDRA_PROJECT_DIR") or os.path.join(ROOT, "ghidra_proj")
PROJECT_NAME = os.environ.get("GHIDRA_PROJECT_NAME") or "RP500"
SCRIPT_PATH = os.path.join(HERE, "ghidra_scripts")
BANK_DIR = os.path.join(ROOT, "08_ghidra_banks")
TMP = os.path.join(os.environ.get("TEMP", tempfile.gettempdir()), "opencode")
BANK = 0x10000


def parse_banks(spec):
    out = []
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            lo, hi = part.split("-")
            out.extend(range(int(lo), int(hi) + 1))
        elif part:
            out.append(int(part))
    return sorted(set(out))


def run(args, logpath):
    with open(logpath, "wb") as fh:
        proc = subprocess.run(args, stdout=fh, stderr=subprocess.STDOUT,
                              timeout=3600)
    return proc.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", default="rp500_v20.bin")
    ap.add_argument("--banks", default="0-15")
    ap.add_argument("--out", default=None)
    ap.add_argument("--keep-logs", action="store_true")
    ap.add_argument("--extra-seeds", nargs="*", default=[],
                    help="explicit extra seed addresses (hex), image-specific")
    ap.add_argument("--far-call-service-bank", type=int, default=None,
                    help="seed this bank with every far-call thunk target")
    ap.add_argument("--far-call-trampoline", default="0399",
                    help="trampoline address used by the far-call thunks")
    args = ap.parse_args()

    if os.path.isabs(args.image):
        img_path = args.image
    else:
        # accept both a bare name and a path relative to the repo root
        cand_root = os.path.join(ROOT, args.image)
        cand_fw = os.path.join(ROOT, "01_source_firmware", args.image)
        img_path = cand_root if os.path.exists(cand_root) else cand_fw
    raw = open(img_path, "rb").read()
    stem = os.path.splitext(os.path.basename(img_path))[0]

    far_targets = set()
    if args.far_call_service_bank is not None:
        tn = int(args.far_call_trampoline, 16)
        tpat = bytes([0x02, (tn >> 8) & 0xFF, tn & 0xFF])
        for k in range(len(raw) // BANK):
            b = raw[k * BANK:(k + 1) * BANK]
            for j in range(3, len(b) - 2):
                if b[j:j + 3] == tpat and b[j - 3] == 0x90:
                    far_targets.add((b[j - 2] << 8) | b[j - 1])
        print("far-call targets: %d (seeded into bank %d)"
              % (len(far_targets), args.far_call_service_bank))
    if not args.out:
        args.out = os.path.join(ROOT, "05_evidence",
                                "2026-12-01_%s_sweep.tsv" % stem)
    os.makedirs(TMP, exist_ok=True)
    os.makedirs(BANK_DIR, exist_ok=True)

    rows = []
    for bank in parse_banks(args.banks):
        data = raw[bank * BANK:(bank + 1) * BANK]
        if not data:
            print("bank %02d: empty, skipped" % bank)
            continue
        slice_name = "%s_bank%02d.bin" % (stem, bank)
        slice_path = os.path.join(BANK_DIR, slice_name)
        if not os.path.exists(slice_path) or open(slice_path, "rb").read() != data:
            with open(slice_path, "wb") as fh:
                fh.write(data)

        seeds_path = os.path.join(TMP, "%s_seeds.txt" % stem)
        with open(seeds_path, "w", encoding="utf-8", newline="\n") as fh:
            seeds = set(seeds_for(data, args.extra_seeds))
            if bank == args.far_call_service_bank:
                seeds |= far_targets
            for s in sorted(seeds):
                fh.write("%04X\n" % s)

        imp_log = os.path.join(TMP, "%s_%02d_import.log" % (stem, bank))
        dum_log = os.path.join(TMP, "%s_%02d_dump.log" % (stem, bank))
        common = [GHIDRA, PROJECT, PROJECT_NAME, "-scriptPath", SCRIPT_PATH]
        rc1 = run(["cmd", "/c", "call"] + common + [
            "-import", slice_path, "-overwrite",
            "-processor", "8051:BE:16:default",
            "-postScript", "SeedBank15.java", seeds_path,
            "-analysisTimeoutPerFile", "1800"], imp_log)
        rc2 = run(["cmd", "/c", "call"] + common + [
            "-process", slice_name, "-noanalysis",
            "-postScript", "DumpBank15.java"], dum_log)
        if rc1 != 0 and rc2 != 0:
            rc_note = " (headless rc=%d/%d)" % (rc1, rc2)
        else:
            rc_note = ""

        funcs, _order = R.parse_log(dum_log)
        accesses = R.analyse(funcs) if funcs else []
        n_dsp = 0
        for e in sorted(funcs):
            f = funcs[e]
            dsp_r = sorted({a["dptr"] for a in f["accesses"]
                            if R.classify(a["dptr"]) == "dsp" and a["dir"] == "R"})
            dsp_w = sorted({a["dptr"] for a in f["accesses"]
                            if R.classify(a["dptr"]) == "dsp" and a["dir"] == "W"})
            cmds = sorted({a["dptr"] for a in f["accesses"]
                           if R.classify(a["dptr"]) == "cmd" and a["dir"] == "W"})
            other = sorted({a["dptr"] for a in f["accesses"]
                            if R.classify(a["dptr"]) == "xdata"})
            if dsp_r or dsp_w:
                n_dsp += 1
            rows.append((bank, "%04X" % e, f["name"], f["size"], len(f["callers"]),
                         " ".join("%04X" % c for c in sorted(f["callers"])),
                         " ".join("%04X" % x for x in dsp_r),
                         " ".join("%04X" % x for x in dsp_w),
                         " ".join("%04X" % x for x in cmds),
                         " ".join("%04X" % x for x in other)))
        print("bank %02d: %4d functions, %3d dsp-window  (%s)%s"
              % (bank, len(funcs), n_dsp, slice_name, rc_note))
        if not funcs:
            print("    no functions - logs kept: %s | %s" % (imp_log, dum_log))
        if not args.keep_logs and funcs:
            for p in (imp_log, dum_log):
                try:
                    os.remove(p)
                except OSError:
                    pass

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("bank\tentry\tname\tsize\tcallers_n\tcallers\tdsp_reads\t"
                 "dsp_writes\te000_writes\tother_xdata\n")
        for r in rows:
            fh.write("\t".join(str(x) for x in r) + "\n")
    print("\nwrote %s: %d rows" % (args.out, len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
