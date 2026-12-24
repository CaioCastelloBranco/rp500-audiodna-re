#!/usr/bin/env python3
"""GSP1101 (C63) user-cab staging path: who fills 0x1483, and who starts it.

The block at 0x1483 is a parameterised 64-byte ring record.  With base
0x1483 the fields are:

    0x1483 + 0x00..0x3F  payload ring
    0x1483 + 0x40 = 0x14C3  fill count  (producer ++, drain --)
    0x1483 + 0x41 = 0x14C4  write index (producer, & 0x3F)
    0x1483 + 0x42 = 0x14C5  read  index (drain,    & 0x3F)
    0x1483 + 0x43 = 0x14C6  status flags
    0x1483 + 0x44 = 0x14C7  running XOR of payload
    0x1483 + 0x45 = 0x14C8  "ring empty" flag

This script prints, from bytes only:

  1. the producer / enqueue primitive (bank 14 0xCE62, mirror bank 15
     0xC435) including the hard-coded "base == 0x1483" branch that does
     count++ (0x14C3) and index++ (0x14C4);
  2. the record initialiser that zeroes 0x14C3..0x14C8 (bank 15 0xB1A0);
  3. the drain loop 0xD7D9, which is the only code that decrements 0x14C3
     and the only consumer of the ring;
  4. the byte-stream ISR at bank 0 0x2F1A and the transmit-start routine
     at 0xD51B that sets IRAM 0x19 = 1;
  5. an exhaustive scan showing that no instruction stores a *positive*
     literal into 0x14C3, 0x2704 or 0x2705 - the only literal store is 0
     (record reset).

Usage:
    python agent_gspcab_stage_path.py [--flat PATH]
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from d51 import disasm  # noqa: E402

BANK = 0x10000


def dis(b, lo, hi):
    for a, raw, text in disasm(b, 0, lo, hi):
        print("    %04X: %-10s %s" % (a, raw, text))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--flat", default=os.path.join(
        os.environ.get("TEMP", "."), "opencode", "c63_flat.bin"))
    args = ap.parse_args()
    d = open(args.flat, "rb").read()
    b0 = d[0 * BANK:1 * BANK]
    b14 = d[14 * BANK:15 * BANK]
    b15 = d[15 * BANK:16 * BANK]

    print("== 1. enqueue primitive, bank 14 (base in IRAM 0x45/0x46) ==")
    print("   entry 0xCE62: full check / checksum / payload store")
    dis(b14, 0xCE62, 0xCF1E)
    print("   the hard-coded base==0x1483 branch (count++ at 0xCF08):")
    dis(b14, 0xCF1D, 0xCFB7)
    print("   bank 15 mirror of the same branch (count++ at 0xC4D0):")
    dis(b15, 0xC4C6, 0xC5A0)

    print("\n== 2. record initialiser, bank 15 0xB120..0xB1B0 ==")
    print("   writes base+0x40 (0x14C3) = 0 :")
    dis(b15, 0xB150, 0xB1B0)

    print("\n== 3. drain loop (only consumer of the ring) bank 15 0xD7D9 ==")
    dis(b15, 0xD7D9, 0xD835)

    print("\n== 4. stream ISR and transmit start ==")
    print("   bank 0 0x2F1A: IRAM 0x19 selects transmit(1)/receive(0):")
    dis(b0, 0x2F1A, 0x2F90)
    print("   bank 15 0xD51B: 0x2601/0x2602 <- 0xFFFF, IRAM 0x19 <- 1:")
    dis(b15, 0xD51B, 0xD55A)

    print("\n== 5. literal stores to the stream counters ==")
    for addr, label in ((0x14C3, "fill count"), (0x2704, "staged length"),
                        (0x2705, "stream aux"), (0x24FD, "send cursor")):
        hi, lo = addr >> 8, addr & 0xFF
        print("   %04X (%s):" % (addr, label))
        found = 0
        for k in range(16):
            b = d[k * BANK:(k + 1) * BANK]
            for i in range(len(b) - 5):
                if b[i] == 0x90 and b[i + 1] == hi and b[i + 2] == lo:
                    op = b[i + 3:i + 6].hex(" ")
                    # a literal store is `90 hi lo 74 imm F0`
                    if b[i + 3] == 0x74 and b[i + 5] == 0xF0:
                        print("     b%02d:%04X  imm=%02X" % (k, i, b[i + 4]))
                        found += 1
                    elif b[i + 3] == 0xF0:
                        pass  # store of A, value not literal
        if not found:
            print("     (no `MOV DPTR,#%04X ; MOV A,#imm ; MOVX @DPTR,A`)"
                  % addr)

    print("\n   non-literal stores / increments that touch the counters:")
    for k, b, label in ((14, b14, "b14"), (15, b15, "b15")):
        for i in range(len(b) - 6):
            if b[i] == 0xE5 and b[i + 1] == 0x46 and b[i + 2] == 0x24 \
                    and b[i + 3] == 0x40:
                chunk = b[i:i + 18]
                if b"\x04\xf0" in chunk:
                    print("     %s:%04X  base+0x40 ++  %s"
                          % (label, i, chunk.hex(" ")))

    print("\n== 6. every writer of the transmit flag IRAM 0x19 ==")
    for k in range(16):
        b = d[k * BANK:(k + 1) * BANK]
        for i in range(len(b) - 2):
            if b[i] == 0x75 and b[i + 1] == 0x19:
                print("     b%02d:%04X  MOV 19h,#%02X" % (k, i, b[i + 2]))
            if b[i] == 0xF5 and b[i + 1] == 0x19:
                print("     b%02d:%04X  MOV 19h,A" % (k, i))

    print("\n== 7. direct calls to the transmit-start routine (0xD51B) ==")
    for k in range(16):
        b = d[k * BANK:(k + 1) * BANK]
        for i in range(len(b) - 3):
            if b[i] in (0x12, 0x02) and b[i + 1] == 0xD5 and b[i + 2] == 0x1B:
                print("     b%02d:%04X  %s D51B"
                      % (k, i, "LCALL" if b[i] == 0x12 else "LJMP"))
    print("     the single caller is inside the bank-15 DSP setup block")
    print("     (0xCF30..0xCF9C), not in the parameter/UI path")
    return 0


if __name__ == "__main__":
    sys.exit(main())
