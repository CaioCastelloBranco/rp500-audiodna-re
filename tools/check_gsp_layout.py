#!/usr/bin/env python3
"""Verify the bank-body offsets of the interleaved GSP images.

The archive previously extracted C48/C63 bodies at `k*0x10008 + 8`.  That is 8
bytes too far: the body (starting with the Keil stub `EA 80 68 02`) begins at
`k*0x10008`, and the 8-byte descriptor follows each body.

This script proves the layout and prints the offset shift, so any address quoted
against the old convention can be corrected.

Usage:
    python check_gsp_layout.py [image]
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT = os.path.join(ROOT, "01_source_firmware", "c63_fw.bin")
STUB = bytes.fromhex("ea806802307a5391")          # C63 bank stub
BASE_BUILD = bytes.fromhex("74032ef582e43426f583")  # DPTR = 0x2603 + index


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT
    d = open(path, "rb").read()
    name = os.path.basename(path)
    print("%s: %d bytes (0x%X)" % (name, len(d), len(d)))

    ok = True
    for k in (0, 1, 2, 15):
        off = k * 0x10008
        good = d[off:off + 8] == STUB
        ok &= good
        print("  body %2d at 0x%06X: stub=%s  bytes=%s"
              % (k, off, good, d[off:off + 8].hex(" ")))
    shifted = d[8:16]
    print("  +8 extraction would start bank 0 with: %s" % shifted.hex(" "))
    print("  (that is inside the stub, not the body start)")

    hits = []
    i = 0
    while True:
        j = d.find(BASE_BUILD, i)
        if j < 0:
            break
        hits.append(j)
        i = j + 1
    hit = hits[0] if hits else None
    print("\nC63 stream base-build pattern (%s):" % BASE_BUILD.hex(" "))
    print("  occurrences: %d" % len(hits))
    if hit is not None:
        print("  first at file 0x%06X = body %d offset 0x%04X"
              % (hit, hit // 0x10008 if hit else 0, hit % 0x10000))
        print("  old convention (+8) would quote offset 0x%04X"
              % (hit % 0x10000 - 8))
        ok &= (hit % 0x10000) == 0x2F46

    print("\nVERDICT: %s" % ("layout confirmed" if ok else "LAYOUT MISMATCH"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
