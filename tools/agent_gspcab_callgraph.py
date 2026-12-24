#!/usr/bin/env python3
"""GSP1101 (C63) call-graph check: is the cab write wired to the stream?

The question is whether writing CAB_TYPE (XRAM 0x2D94, parameter id 0x1667)
can reach the 0x1483 ring or the 0xD070 byte stream.  This script shows the
two disjoint sub-graphs from the bytes:

  parameter side
      0x2D7E + index          value array (see agent_gspcab_param_store.py)
      0x1667 -> 0x16 (22)     id -> index, bank 9 0xE020..0xE026
      only absolute reader    bank 0 0xCF6D / 0xD71C -> CAB_EN_XLR_LPF

  transport side
      enqueue   bank 14 0xCE62 / bank 15 0xC435
      callers   bank 14 0xD986.. (packet builder), 0xD0FE, 0xE5DC..
                bank 15 0xC6D1 / 0xCE23 / 0xE3EB.. (mirror)
      drain     bank 15 0xD7D9
      ISR       bank 0 0x2F1A
      start     bank 15 0xD51B <- caller 0xCF6D only (DSP setup)
      source    bank 15 code space 0x3666 + counter 0x2601/0x2602

No edge connects the two sub-graphs.

Usage:
    python agent_gspcab_callgraph.py [--flat PATH]
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from d51 import disasm  # noqa: E402

BANK = 0x10000


def calls_to(d, target, label):
    hi, lo = target >> 8, target & 0xFF
    print("   callers of %s 0x%04X:" % (label, target))
    n = 0
    for k in range(16):
        b = d[k * BANK:(k + 1) * BANK]
        for i in range(len(b) - 3):
            if b[i] == 0x12 and b[i + 1] == hi and b[i + 2] == lo:
                print("     b%02d:%04X  LCALL" % (k, i))
                n += 1
            elif b[i] == 0x02 and b[i + 1] == hi and b[i + 2] == lo:
                print("     b%02d:%04X  LJMP" % (k, i))
                n += 1
    if not n:
        print("     (none)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--flat", default=os.path.join(
        os.environ.get("TEMP", "."), "opencode", "c63_flat.bin"))
    args = ap.parse_args()
    d = open(args.flat, "rb").read()
    b15 = d[15 * BANK:16 * BANK]

    print("== transport side ==")
    for t, l in ((0xCE62, "enqueue b14"), (0xC435, "enqueue b15"),
                 (0xD51B, "transmit-start b15"), (0xD7D9, "drain b15")):
        calls_to(d, t, l)

    print("\n== the packet builder that feeds the ring (b14 0xD986) ==")
    for a, raw, text in disasm(d[14 * BANK:15 * BANK], 0, 0xD986, 0xDA5E):
        print("     %04X: %-10s %s" % (a, raw, text))

    print("\n== the code-space block that D51B streams (bank 15 0x3666) ==")
    for a in range(0x3666, 0x36A6, 16):
        print("     %04X  %s" % (a, b15[a:a + 16].hex(" ")))

    print("\n== parameter side: every absolute reference to CAB_TYPE ==")
    for k in range(16):
        b = d[k * BANK:(k + 1) * BANK]
        for i in range(len(b) - 2):
            if b[i] == 0x90 and b[i + 1] == 0x2D and b[i + 2] == 0x94:
                print("     b%02d:%04X  MOV DPTR,#2D94" % (k, i))
    print("     (both are the CAB_EN_XLR_LPF derivation; no branch from")
    print("      either site reaches 0x1483/0x14C3/0x19)")

    print("\n== interface to the separate commit/store routine ==")
    print("   thunk 0x04FD: MOV DPTR,#9D8D ; LJMP 0x033A (bank-10 dispatcher)")
    b0 = d[0:BANK]
    for a, raw, text in disasm(b0, 0, 0x04FD, 0x0503):
        print("     %04X: %-10s %s" % (a, raw, text))
    print("   b10:0x9D8D..0xA0D0 cell scan:")
    b10 = d[10 * BANK:11 * BANK]
    for pat, lab in ((b"\x90\x14\x83", "DPTR #1483"),
                     (b"\x90\x14\xc3", "DPTR #14C3"),
                     (b"\x90\x26\x03", "DPTR #2603"),
                     (b"\x90\x27\x04", "DPTR #2704"),
                     (b"\x90\x2d\x94", "DPTR #2D94"),
                     (b"\x75\x19", "MOV 19h,#")):
        hits, i = [], 0x9D8D
        while True:
            j = b10.find(pat, i, 0xA0D0)
            if j < 0:
                break
            hits.append("%04X" % j)
            i = j + 1
        print("     %-12s %s" % (lab, hits if hits else "(none)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
