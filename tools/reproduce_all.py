#!/usr/bin/env python3
"""Prove the archive from a clean checkout, as far as static analysis can.

Runs, in order:

  1. generates %TEMP%/opencode/c63_flat.bin from the tracked C63 image (if missing)
  2. verify_all.py            (253 archive/image/format checks)
  3. audit_claims.py          (every load-bearing claim re-derived)
  4. prove_claims.py          (the old-vs-new claims ledger)
  5. far_call_targets.py      (16 dispatchers; 95 bank-15 targets)
  6. gsp_block_pump.py        (the GSP 0x1483 pump)
  7. agent_dspgate_probe.py --list-patch (the DSPGATE images and bytes)

It needs only Python.  Ghidra and SDCC are *not* needed for these checks:
Ghidra is only needed to regenerate the project databases, and SDCC only to
run the full uCsim simulation (`agent_dspgate_probe.py --runs N`).

Usage:
    python 04_analysis_scripts/reproduce_all.py [--quick] [--verbose]
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TMP = os.path.join(os.environ.get("TEMP", "."), "opencode")
C63_FLAT = os.path.join(TMP, "c63_flat.bin")


def run(name, args, expect=None, timeout=1800, verbose=False):
    print("\n=== %s ===" % name, flush=True)
    p = subprocess.run([sys.executable] + args, cwd=ROOT, capture_output=True,
                       text=True, timeout=timeout)
    out = (p.stdout or "") + (p.stderr or "")
    if verbose:
        print(out)
    else:
        tail = [ln for ln in out.splitlines() if ln.strip()][-4:]
        for ln in tail:
            print("  " + ln)
    ok = p.returncode == 0
    if ok and expect and expect not in out:
        ok = False
        print("  MISSING EXPECTED: %s" % expect)
    print("  -> %s" % ("PASS" if ok else "FAIL"), flush=True)
    return (name, ok)


def ensure_flat(verbose):
    if os.path.exists(C63_FLAT):
        print("C63 flat image present: %s" % C63_FLAT)
        return ("C63 flat image", True)
    os.makedirs(TMP, exist_ok=True)
    print("C63 flat image missing; generating it...")
    return run("bank_extract C63",
               [os.path.join("04_analysis_scripts", "bank_extract.py"),
                os.path.join("01_source_firmware", "c63_fw.bin"),
                "--out", C63_FLAT],
               expect="flat", verbose=verbose)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true",
                    help="run only the three test suites")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    print("RP500/GSP archive reproduction")
    print("root: %s" % ROOT)
    print("python: %s" % sys.version.split()[0])

    results = [ensure_flat(args.verbose)]
    results.append(run("verify_all", ["verify_all.py"],
                       expect="RESULT: ALL CHECKS PASS", verbose=args.verbose))
    results.append(run("audit_claims",
                       [os.path.join("04_analysis_scripts", "audit_claims.py")],
                       expect="checks passed", verbose=args.verbose))
    results.append(run("prove_claims",
                       [os.path.join("04_analysis_scripts", "prove_claims.py")],
                       expect="new claims hold", verbose=args.verbose))

    if not args.quick:
        results.append(run(
            "far_call_targets",
            [os.path.join("04_analysis_scripts", "far_call_targets.py"),
             "--inventory", os.path.join("05_evidence", "2026-12-01_rp500_inventory.tsv")],
            expect="bank-15 API (0x0399 subset): 95", verbose=args.verbose))
        results.append(run(
            "gsp_block_pump",
            [os.path.join("04_analysis_scripts", "gsp_block_pump.py")],
            expect="drain loop", verbose=args.verbose))
        results.append(run(
            "dspgate_patch",
            [os.path.join("04_analysis_scripts", "agent_dspgate_probe.py"),
             "--length", "0", "--list-patch"],
            expect="0x0FBE9F", verbose=args.verbose))

    print("\n" + "=" * 70)
    bad = [n for n, ok in results if not ok]
    for n, ok in results:
        print("  %-20s %s" % (n, "PASS" if ok else "FAIL"))
    print("=" * 70)
    if bad:
        print("RESULT: FAIL (%s)" % ", ".join(bad))
        return 1
    print("RESULT: ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
