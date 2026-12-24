#!/usr/bin/env python3
"""Re-derive the RP500 (v2.0 flat image) cabinet name table.

The RP500 exposes 28 factory cabinets.  In the flat 16 x 64 KiB image the
cabinet menu is a table of 16-bit pointers into a block of NUL-terminated
ASCII names.  For each bank we scan runs of 2-byte big-endian values that
point inside the same bank and land on the start of a printable
NUL-terminated string.  Both byte alignments are tried (a little-endian u16
array read at one parity is the same byte stream as a big-endian u16 array
read at the other parity).  Runs of at least --min-entries are listed; the
cabinet table is the run whose names match the abbreviations printed in the
RP500 manual.

All names are read from the image; nothing is filled in or guessed.

Usage:
    python agent_rp500_cab_tables.py [--image PATH] [--min-entries N]
"""
from __future__ import annotations

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_IMAGE = os.path.join(ROOT, "01_source_firmware", "rp500_v20.bin")
DEFAULT_MANUAL = os.path.join(ROOT, "03_docs", "RP500_OM_EN.txt")
BANK = 0x10000

# Cabinet abbreviations as printed in RP500_OM_EN.txt ("Cabinet" section).
# Used only to recognise the table; names are never taken from this list.
MANUAL_CAB_TOKENS = frozenset({
    "champ1x8", "dlux1x12", "dxrv1x12", "brit1x12", "gbsn1x12",
    "bman2x12", "twin2x12", "brit2x12", "jazz2x12", "bman4x10",
    "clas4x12", "gren4x12", "fane4x12", "botq4x12", "vntg4x12",
    "rect4x12", "solo4x12", "brgt2x12", "metl4x12", "rock4x12",
    "altr4x12", "dvtg4x12", "chnk4x12", "spnk4x12", "digispkr",
    "direct", "dread ac", "jumbo ac",
})


def norm(name):
    return " ".join(name.strip().lower().split())


def string_at(bank, off):
    """Return the ASCII string starting at off, or None if not a string start."""
    if off < 0 or off >= len(bank):
        return None
    end = bank.find(b"\x00", off)
    if end < 0:
        return None
    if not 1 <= end - off <= 48:
        return None
    chunk = bank[off:end]
    if any(c < 0x20 or c > 0x7E for c in chunk):
        return None
    if off > 0 and 0x20 <= bank[off - 1] <= 0x7E:
        return None  # inside a longer string, not a start
    return chunk.decode("ascii")


def scan_bank(bank, min_entries, parity=0):
    """Maximal runs of same-bank 16-bit big-endian pointers to ASCII strings."""
    runs, cur = [], []
    for off in range(parity, len(bank) - 1, 2):
        val = (bank[off] << 8) | bank[off + 1]
        name = string_at(bank, val) if val < len(bank) else None
        if name is None:
            if len(cur) >= min_entries:
                runs.append(cur)
            cur = []
        else:
            cur.append((off, val, name))
    if len(cur) >= min_entries:
        runs.append(cur)
    return runs


def scan_id_runs(bank, lo, hi, min_entries):
    """Runs of little-endian u16 values in [lo, hi] (cab-ID arrays)."""
    runs, cur = [], []
    for off in range(0, len(bank) - 1, 2):
        val = bank[off] | (bank[off + 1] << 8)
        if lo <= val <= hi:
            cur.append((off, val))
        else:
            if len(cur) >= min_entries:
                runs.append(cur)
            cur = []
    if len(cur) >= min_entries:
        runs.append(cur)
    return runs


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--image", default=DEFAULT_IMAGE)
    ap.add_argument("--manual", default=DEFAULT_MANUAL)
    ap.add_argument("--min-entries", type=int, default=10)
    args = ap.parse_args()

    data = open(args.image, "rb").read()
    if len(data) != 16 * BANK:
        print("warning: image is 0x%X bytes, expected 0x%X"
              % (len(data), 16 * BANK))
    banks = [data[k * BANK:(k + 1) * BANK] for k in range(len(data) // BANK)]
    print("image : %s" % args.image)
    print("size  : 0x%X  banks: %d" % (len(data), len(banks)))

    candidates = []
    for bno, bank in enumerate(banks):
        for parity in (0, 1):
            for run in scan_bank(bank, args.min_entries, parity):
                candidates.append((bno, run))
    print("\ncandidate pointer tables (>= %d entries):" % args.min_entries)
    for bno, run in candidates:
        names = [n for _, _, n in run]
        preview = " | ".join(names[:6])
        if len(names) > 6:
            preview += " ..."
        print("  bank %2d  off 0x%04X  n=%2d  align=%d  %s"
              % (bno, run[0][0], len(run), run[0][0] & 1, preview))

    def cab_score(run):
        return sum(1 for _, _, n in run if norm(n) in MANUAL_CAB_TOKENS)

    if not candidates:
        print("\nno candidate pointer table found")
        return 1
    best_bno, best = max(candidates, key=lambda c: cab_score(c[1]))
    score = cab_score(best)
    print("\ncabinet table: bank %d  off 0x%04X  n=%d  manual-name score %d/%d"
          % (best_bno, best[0][0], len(best), score,
             len(MANUAL_CAB_TOKENS)))
    if score < 10:
        print("  !! does not look like the cabinet table")
        return 2

    manual_text = ""
    try:
        manual_text = open(args.manual, "r", encoding="latin1").read().lower()
    except OSError:
        print("  (manual not found, skipping text cross-check)")

    print("  idx  ptr    target  name")
    matched = 0
    for i, (poff, target, name) in enumerate(best):
        in_manual = norm(name) in manual_text
        matched += in_manual
        print("  %2d   0x%04X 0x%04X  %-9r %s"
              % (i, poff, target, name,
                 "manual" if in_manual else "NOT-IN-MANUAL"))
    print("  manual cross-check: %d/%d names appear in %s"
          % (matched, len(best), os.path.basename(args.manual)))

    # Related cab-ID array (order-aligned evidence; not used to name anything).
    id_runs = []
    for bno, bank in enumerate(banks):
        for run in scan_id_runs(bank, 560, 660, 15):
            id_runs.append((bno, run))
    print("\nrelated 16-bit cab-ID arrays (values 560..660):")
    for bno, run in id_runs:
        print("  bank %d  off 0x%04X  n=%d  %s"
              % (bno, run[0][0], len(run), [v for _, v in run]))
        if len(run) in (len(best), len(best) - 1):
            for i, (_, v) in enumerate(run):
                if i < len(best):
                    print("     id[%2d] = %d  (name[%d] = %s)"
                          % (i, v, i, best[i][2]))
    return 0


if __name__ == "__main__":
    sys.exit(main())