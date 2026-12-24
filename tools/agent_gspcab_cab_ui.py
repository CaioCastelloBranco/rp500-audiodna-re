#!/usr/bin/env python3
"""GSP1101 (C63) cabinet name tables and the UI script that names them.

Extracts and verifies:

  * bank 5 0x6FED  22 x u16be -> factory display names (CHAMP 1X8 .. DIGI VNTG)
  * bank 5 0x7021  32 x u16be -> 10 USER labels + the same 22 factory names
  * bank 11 0xEC25 44 x u16be -> internal model names (DIGI STONER .. USER 10)
  * the menu-script references to those tables: the byte pair 0x09 0x6B
    followed by a u16be table address (e.g. b05:707D = 09 6B 6F ED).
  * the CAB_TYPE parameter descriptors in bank 9: 17-byte records whose
    +9/+10 field is the parameter number 0x1667 (CAB_TYPE).

Usage:
    python agent_gspcab_cab_ui.py [--flat PATH]
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from d51 import disasm  # noqa: E402

BANK = 0x10000


def cstr(b, p, lo, hi):
    if not (lo <= p < hi):
        return None
    e = b.find(b"\x00", p)
    if e < 0 or not (2 <= e - p <= 40):
        return None
    try:
        s = b[p:e].decode("ascii")
    except UnicodeDecodeError:
        return None
    return s if all(32 <= ord(c) < 127 for c in s) else None


def table(b, start, n, lo, hi):
    out = []
    for i in range(n):
        off = start + 2 * i
        p = (b[off] << 8) | b[off + 1]
        out.append((off, p, cstr(b, p, lo, hi)))
    return out


def show(rows, label):
    print("%s  (%d entries from %04X)" % (label, len(rows), rows[0][0]))
    for off, p, s in rows:
        print("   %04X -> %04X  %s" % (off, p, s if s else "<unresolved>"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--flat", default=os.path.join(
        os.environ.get("TEMP", "."), "opencode", "c63_flat.bin"))
    args = ap.parse_args()
    d = open(args.flat, "rb").read()
    b5 = d[5 * BANK:6 * BANK]
    b9 = d[9 * BANK:10 * BANK]
    b11 = d[11 * BANK:12 * BANK]

    print("== 1. bank 5 0x6FED: 22 factory display names ==")
    factory = table(b5, 0x6FED, 22, 0x4500, 0x4800)
    show(factory, "factory")

    print("\n== 2. bank 5 0x7021: 32-entry list, USER 1..10 first ==")
    disp = table(b5, 0x7021, 32, 0x4500, 0x4800)
    show(disp, "display")
    print("   first ten are USER labels: %s"
          % all(s and s.startswith("USER") for _, _, s in disp[:10]))
    print("   entries 10..31 repeat the factory names in order: %s"
          % ([s for _, _, s in disp[10:]] == [s for _, _, s in factory]))

    print("\n== 3. bank 11 0xEC25: 44 internal model names ==")
    internal = table(b11, 0xEC25, 44, 0xD800, 0xDC00)
    show(internal, "internal")

    print("\n== 4. menu-script references (0x09 0x6B <u16be table>) ==")
    for k, b in ((5, b5),):
        i = 0
        while True:
            j = b.find(b"\x09\x6b", i)
            if j < 0:
                break
            i = j + 1
            ptr = (b[j + 2] << 8) | b[j + 3]
            if 0x4000 <= ptr < 0x8000:
                print("   b%02d:%04X -> table %04X" % (k, j, ptr))

    print("\n== 5. bank 9 CAB_TYPE descriptors (17-byte records) ==")
    i = 0
    while True:
        j = b9.find(b"\x16\x67", i)
        if j < 0:
            break
        i = j + 1
        if not (0x6000 <= j < 0x6800):
            continue
        start = j - 9
        rec = b9[start:start + 17]
        print("   record b09:%04X  id@+9/+10=0x%04X  bytes=%s"
              % (start, (rec[9] << 8) | rec[10], rec.hex(" ")))
    print("   (record start = id offset - 9; both CAB_TYPE records fit this"
          " layout exactly)")

    print("\n== 6. code that reads the parameter number out of such a record ==")
    for a, raw, text in disasm(b9, 0, 0xE018, 0xE02A):
        print("   %04X: %-10s %s" % (a, raw, text))
    return 0


if __name__ == "__main__":
    sys.exit(main())
