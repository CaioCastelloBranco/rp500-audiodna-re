#!/usr/bin/env python3
"""Apply the Keil C51 symbol table to every bank program in the RP500 project.

Wraps ApplySymbols.java: one headless call per bank, since each bank is its own
Ghidra program.  Idempotent - re-running renames rather than duplicates.

Usage:
    python apply_keil_symbols.py [--banks 0-15] [--tsv path.tsv]
"""
import argparse
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from bank_sweep import parse_banks  # noqa: E402

from ghidra_env import analyze_headless  # noqa: E402
GHIDRA = analyze_headless()
PROJECT = os.environ.get("GHIDRA_PROJECT_DIR") or os.path.join(ROOT, "ghidra_proj")
PROJECT_NAME = os.environ.get("GHIDRA_PROJECT_NAME") or "RP500"
SCRIPT_PATH = os.path.join(HERE, "ghidra_scripts")
DEFAULT_TSV = os.path.join(ROOT, "05_evidence", "2026-12-01_keil_symbols.tsv")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", default="rp500_v20.bin")
    ap.add_argument("--banks", default="0-15")
    ap.add_argument("--tsv", default=DEFAULT_TSV)
    args = ap.parse_args()

    stem = os.path.splitext(os.path.basename(args.image))[0]
    total_r = total_c = total_s = 0
    for bank in parse_banks(args.banks):
        program = "%s_bank%02d.bin" % (stem, bank)
        out = subprocess.run(
            ["cmd", "/c", "call", GHIDRA, PROJECT, PROJECT_NAME,
             "-process", program, "-noanalysis",
             "-scriptPath", SCRIPT_PATH,
             "-postScript", "ApplySymbols.java", args.tsv, str(bank)],
            capture_output=True, text=True, timeout=1800)
        text = (out.stdout or "") + (out.stderr or "")
        m = re.search(r"APPLY\trenamed\t(\d+)\tcreated\t(\d+)\tskipped\t(\d+)", text)
        if not m:
            print("bank %02d: no APPLY result (rc=%d)" % (bank, out.returncode))
            continue
        r, c, s = (int(x) for x in m.groups())
        total_r += r
        total_c += c
        total_s += s
        print("bank %02d: renamed %2d, created %2d, skipped %d" % (bank, r, c, s))
    print("\ntotal: renamed %d, created %d, skipped %d (named %d)"
          % (total_r, total_c, total_s, total_r + total_c))
    return 0


if __name__ == "__main__":
    sys.exit(main())
