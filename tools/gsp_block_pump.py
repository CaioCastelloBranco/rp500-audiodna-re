#!/usr/bin/env python3
"""Map the GSP1101 (C63) 0x1483 block pump and its address-space collisions.

Three things are extracted:

1. the drain loop at bank 15 `0xD7D9` (source `0x1483 + ring index`, destination
   `0x2603 + 3 + offset`);
2. the base-parameterised field accesses in the routines that operate on the
   `0x1483` record (IRAM `0x45/0x46` holds the record base);
3. the *code-space* 5-byte table at 0x1480/0x1482/0x1484, read with `MOVC`,
   which is unrelated to XRAM `0x1483` despite sharing the number.

Usage:
    python gsp_block_pump.py [--flat %TEMP%\\opencode\\c63_flat.bin]
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from d51 import disasm  # noqa: E402

BANK = 0x10000
BASE = 0x1483

# Routines that take the record base from IRAM 0x45/0x46.
REGIONS = [
    (3, 0xE960, 0xEA80, "bank 3 validator/committer"),
    (15, 0xD7D9, 0xD834, "bank 15 drain loop"),
    (0, 0xE554, 0xE5A2, "bank 0 record consumer"),
]


def dis(b, lo, hi):
    for a, raw, text in disasm(b, 0, lo, hi):
        print("  %04X: %-10s %s" % (a, raw, text))


def field_accesses(b, lo, hi_end):
    """Find `MOV A,46h ; ADD A,#imm ; ... ADDC A,#hi` -> base+imm+hi*0x100."""
    out = {}
    for i in range(lo, hi_end - 4):
        if b[i] != 0xE5 or b[i + 1] != 0x46 or b[i + 2] != 0x24:
            continue
        imm = b[i + 3]
        hi_byte = 0
        for j in range(i + 4, min(i + 14, hi_end)):
            if b[j] == 0x34:          # ADDC A,#hi
                hi_byte = b[j + 1]
                break
            if b[j] == 0x35 and b[j + 1] == 0x45:  # ADDC A,45h (base high)
                hi_byte = 0
                break
        addr = (BASE + imm + (hi_byte << 8)) & 0xFFFF
        out.setdefault(addr, []).append(i)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--flat", default=os.path.join(
        os.environ.get("TEMP", "."), "opencode", "c63_flat.bin"))
    args = ap.parse_args()

    d = open(args.flat, "rb").read()
    b15 = d[15 * BANK:16 * BANK]

    print("== 1. drain loop: bank 15 0xD7D9 ==")
    dis(b15, 0xD7D9, 0xD834)
    print("  resolved with base 0x1483:")
    print("    source      = 0x1483 + (XRAM 0x14C5 post-incremented, & 0x3F)")
    print("    destination = 0x2603 + 3 + XRAM 0x2704")
    print("    count       = XRAM 0x14C3 (decrements)")
    print("    done flag   = XRAM 0x14C8")
    print("    total       = XRAM 0x2705 (compared as length-1)")

    print("\n== 2. base-parameterised fields (base = 0x1483) ==")
    for bank, lo, hi, label in REGIONS:
        b = d[bank * BANK:(bank + 1) * BANK]
        fields = field_accesses(b, lo, hi)
        print("  %s (bank %d %04X-%04X):" % (label, bank, lo, hi))
        for addr in sorted(fields):
            at = " ".join("%04X" % a for a in fields[addr][:3])
            print("    %04X  (at %s)" % (addr, at))

    print("\n== 3. code-space 5-byte table (MOVC, not the XRAM block) ==")
    shown = 0
    for k in range(16):
        b = d[k * BANK:(k + 1) * BANK]
        for i in range(len(b) - 8):
            if b[i:i + 4] == bytes.fromhex("34 14 F5 83"):
                print("  bank %02d:%04X" % (k, i))
                dis(b, max(0, i - 8), i + 8)
                shown += 1
    print("  -> %d sites; each ends in MOVC (code space), so this is a" % shown)
    print("     separate table at bank-relative 0x1480/0x1482/0x1484.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
