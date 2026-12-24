#!/usr/bin/env python3
"""GSP1101 (C63) parameter store: index -> CAB_TYPE cell.

Proves, from bytes only:

  * bank 8 0xE8EC is a 176-entry table of big-endian pointers to parameter
    names; index 22 is "CAB_TYPE", index 19 "AMP_TYPE", index 173
    "CAB_EN_XLR_LPF".
  * the live parameter *values* are a contiguous 176-byte XRAM array at
    0x2D7E; index i is stored at 0x2D7E + i, so CAB_TYPE is XRAM 0x2D94.
  * the parameter *number* carried by the UI descriptors is 0x1651 + index
    (CAB_TYPE = 0x1667); the UI accessor subtracts 0x1651, bounds-checks
    against 0xB0 (176) and stores to 0x2D7E + index.
  * the only instructions that name the CAB_TYPE cell directly are the two
    duplicate copies of the CAB_EN_XLR_LPF derivation (bank 0 0xCF6D and
    0xD71C); both compare the cab value with 0x19 (25).

Nothing here is hardware.  It is a static decode of the corrected flat image
(%TEMP%\\opencode\\c63_flat.bin, bank k at k*0x10000).

Usage:
    python agent_gspcab_param_store.py [--flat PATH]
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from d51 import disasm  # noqa: E402

BANK = 0x10000
NAME_TABLE = 0xE8EC          # bank 8, 2-byte BE pointers, 176 entries
VALUE_BASE = 0x2D7E          # XRAM, 176 bytes
PARAM_ID_BASE = 0x1651       # param number of index 0
INDEX_CAB = 22
INDEX_AMP = 19
INDEX_XLR = 173


def dis(b, lo, hi):
    for a, raw, text in disasm(b, 0, lo, hi):
        print("    %04X: %-10s %s" % (a, raw, text))


def name_at(b8, p):
    e = b8.find(b"\x00", p)
    if e < 0 or not (2 <= e - p <= 40):
        return None
    try:
        s = b8[p:e].decode("ascii")
    except UnicodeDecodeError:
        return None
    return s if all(32 <= ord(c) < 127 for c in s) else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--flat", default=os.path.join(
        os.environ.get("TEMP", "."), "opencode", "c63_flat.bin"))
    args = ap.parse_args()
    d = open(args.flat, "rb").read()
    b8 = d[8 * BANK:9 * BANK]
    b0 = d[0 * BANK:1 * BANK]
    b9 = d[9 * BANK:10 * BANK]

    print("== 1. name table bank 8 %04X ==" % NAME_TABLE)
    names = {}
    for i in range(176):
        off = NAME_TABLE + 2 * i
        p = (b8[off] << 8) | b8[off + 1]
        names[i] = name_at(b8, p)
    for i in (0, INDEX_AMP, INDEX_CAB, INDEX_XLR, 175):
        print("   index %3d ptr=%04X name=%s  -> XRAM %04X  id %04X"
              % (i, (b8[NAME_TABLE + 2 * i] << 8) | b8[NAME_TABLE + 2 * i + 1],
                 names[i], VALUE_BASE + i, PARAM_ID_BASE + i))

    print("\n== 2. cleared each preset init: bank 0 0xCD09..0xCD2B ==")
    print("   index cell 0x2D6E, limit 0xB0 (176), array base 0x2D7E:")
    dis(b0, 0xCD09, 0xCD2E)

    print("\n== 3. UI accessor: id-0x1651, bound 0xB0, store 0x2D7E+idx ==")
    print("   bank 9 0xE000..0xE052:")
    dis(b9, 0xE000, 0xE052)

    print("\n== 4. direct references to the CAB_TYPE cell 0x2D94 ==")
    for k in range(16):
        b = d[k * BANK:(k + 1) * BANK]
        for i in range(len(b) - 2):
            if b[i] == 0x90 and b[i + 1] == 0x2D and b[i + 2] == 0x94:
                print("   b%02d:%04X  MOV DPTR,#2D94" % (k, i))

    print("\n   bank 0 0xCF55..0xCF84 (CAB_EN_XLR_LPF derivation, copy 1):")
    dis(b0, 0xCF55, 0xCF84)
    print("\n   bank 0 0xD704..0xD733 (copy 2):")
    dis(b0, 0xD704, 0xD733)

    print("\n== 5. absolute neighbours used by the same routine ==")
    for addr, idx in ((0x2D91, INDEX_AMP), (0x2D94, INDEX_CAB),
                      (0x2DAA, 44), (0x2E15, 151), (0x2E2B, INDEX_XLR)):
        print("   XRAM %04X = 0x2D7E+%d -> index %d (%s)"
              % (addr, addr - VALUE_BASE, idx, names[idx]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
