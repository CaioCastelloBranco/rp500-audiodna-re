#!/usr/bin/env python3
"""Cross-reference and port-access map for the RP500 DSP driver.

Independent of Ghidra: walks the image with the in-house `d51` disassembler and
reports

  * every LCALL/LJMP/ACALL/AJMP that targets a driver entry point,
  * every MOVX through a constant DPTR in the driver region, with the address,
  * every immediate written to the 0xE000 command port.

The DPTR association (MOV DPTR,#imm ... MOVX @DPTR,A) is what Ghidra's reference
manager cannot see, so this is the complementary half of the Ghidra dump.

Usage:
    python dsp_driver_xref.py [image.bin] [--json out.json]
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from d51 import disasm  # noqa: E402

BANK = 0x10000
NBANKS = 16

# Entry points under study (bank 15 of rp500_v20.bin).
ENTRIES = {
    0xB864: "cfg_copy_reset",
    0xB86A: "cfg_copy_loop",
    0xB8A2: "cfg_copy_done",
    0xBE00: "stream_arm",
    0xBE24: "stream_wait",
    0xBE4C: "stream_byte",
    0xBE73: "stream_nosend",
    0xBE97: "stream_pump",
    0xBEA8: "stream_movc",
    0xBEB0: "stream_abort",
}

# Instruction pages for AJMP/ACALL: target = ((pc+2) & 0xF800) | (op&0xE0)<<3 | imm
def ajmp_target(pc, op, imm):
    return ((pc + 2) & 0xF800) | ((op & 0xE0) << 3) | imm


def scan_refs(banks, entries):
    hits = []
    for b, data in enumerate(banks):
        for i in range(len(data) - 2):
            op = data[i]
            if op == 0x12 or op == 0x02:  # LCALL / LJMP
                tgt = (data[i + 1] << 8) | data[i + 2]
                if tgt in entries:
                    hits.append((b, i, "LCALL" if op == 0x12 else "LJMP", tgt))
            elif op in (0x11, 0x31, 0x51, 0x71, 0x91, 0xB1, 0xD1, 0xF1,
                        0x01, 0x21, 0x41, 0x61, 0x81, 0xA1, 0xC1, 0xE1):
                tgt = ajmp_target(i, op, data[i + 1])
                if tgt in entries:
                    hits.append((b, i, "ACALL" if op & 0x10 else "AJMP", tgt))
    return hits


def scan_dptr_movx(data, lo, hi):
    """Return (addr, dptr, direction, src) for constant-DPTR MOVX in [lo,hi)."""
    out = []
    dptr = None
    last_mov = None
    for a, raw, text in disasm(data, 0, lo, hi):
        if text.startswith("MOV DPTR,#"):
            dptr = int(text.split("#")[1].rstrip("h"), 16)
            last_mov = a
        elif text == "MOVX @DPTR,A":
            out.append((a, dptr, "W", last_mov))
        elif text == "MOVX A,@DPTR":
            out.append((a, dptr, "R", last_mov))
        elif text.startswith("MOV DPTR") or text in ("INC DPTR", "DEC DPTR",
                                                     "MOVX @R0,A", "MOVX @R1,A"):
            dptr = None
            last_mov = None
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image", nargs="?", default="rp500_v20.bin")
    ap.add_argument("--json")
    args = ap.parse_args()
    path = args.image if os.path.isabs(args.image) else os.path.join(
        ROOT, "01_source_firmware", args.image)
    raw = open(path, "rb").read()
    banks = [raw[k * BANK:(k + 1) * BANK] for k in range(NBANKS)]

    refs = scan_refs(banks, ENTRIES)
    print("== references to driver entry points ==")
    print("   (addresses are bank-relative: only bank15 rows refer to this code)")
    for b, off, kind, tgt in refs:
        tag = "bank15" if b == 15 else "other bank - its own 0x%04X" % tgt
        print("  bank%-2d %04X: %-6s -> %04X  %-14s [%s]" %
              (b, off, kind, tgt, ENTRIES[tgt], tag))

    print()
    print("== constant-DPTR MOVX in bank15 0xB000-0xC000 ==")
    accesses = scan_dptr_movx(banks[15], 0xB000, 0xC000)
    for a, dptr, rw, src in accesses:
        print("  %04X: %s %s  (DPTR set at %s)" %
              (a, rw, ("0x%04X" % dptr) if dptr is not None else "?", 
               ("%04X" % src) if src else "?"))

    print()
    print("== immediate writes to 0xE000 (whole image) ==")
    hits = []
    for b, data in enumerate(banks):
        for i in range(len(data) - 6):
            if data[i] == 0x90 and data[i + 1] == 0xE0 and data[i + 2] == 0x00:
                # look ahead for MOV A,#imm ; MOVX @DPTR,A within 8 bytes
                for j in range(i + 3, min(i + 12, len(data) - 1)):
                    if data[j] == 0x74 and data[j + 2] == 0xF0:
                        hits.append((b, i, data[j + 1]))
                        break
                    if data[j] == 0xF0:
                        hits.append((b, i, None))
                        break
    for b, off, val in hits:
        print("  bank%-2d %04X: 0xE000 <- %s" %
              (b, off, ("0x%02X" % val) if val is not None else "A(var)"))

    payload = {
        "image": os.path.basename(path),
        "refs": [{"bank": b, "offset": off, "kind": k, "target": t,
                  "name": ENTRIES[t]} for b, off, k, t in refs],
        "movx_bank15": [{"at": a, "dptr": d, "rw": rw, "dptr_set_at": s}
                        for a, d, rw, s in accesses],
        "e000_writes": [{"bank": b, "offset": off, "value": v}
                        for b, off, v in hits],
    }
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        print("\nwrote %s" % args.json)


if __name__ == "__main__":
    main()
