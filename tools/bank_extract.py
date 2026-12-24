#!/usr/bin/env python3
"""Normalise a product image to a flat sequence of 64 KB bank bodies.

Three layouts occur in the corpus:

  flat            every bank at k*0x10000            (RP500, GSP v11..vC20)
  interleaved16   16 x (8-byte descriptor + 64 KB)   (c48_fw.bin, c63_fw.bin)
  bank0+desc      bank 0 at 0, then 8-byte descriptors between banks
                                                     (rp1000*.bin, rp355*.bin)

Both at51 libfind and the Ghidra sweep need bank-relative offsets, so a
normalised copy is written with the descriptors removed and a short final bank
padded with 0xFF.

Usage:
    python bank_extract.py <image> --out flat.bin
    python bank_extract.py <image> --list
"""
import argparse
import os
import sys

BANK = 0x10000


def offsets(raw):
    n = len(raw)
    if n % BANK == 0:
        return [k * BANK for k in range(n // BANK)], "flat"
    if n == 0x100080:
        return [k * 0x10008 for k in range(16)], "interleaved16"
    if n in (0x100070, 0xB0048):
        nb = 16 if n == 0x100070 else 11
        return [0] + [k * BANK + (k - 1) * 8 for k in range(1, nb)], "bank0+desc"
    raise SystemExit("unknown layout: %d bytes (0x%X)" % (n, n))


def extract(raw):
    offs, kind = offsets(raw)
    out = bytearray()
    for o in offs:
        body = raw[o:o + BANK]
        if len(body) < BANK:
            body = body + b"\xff" * (BANK - len(body))
        out += body
    return bytes(out), offs, kind


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--out")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    raw = open(args.image, "rb").read()
    flat, offs, kind = extract(raw)
    if args.list:
        print("%s: %s, %d banks" % (os.path.basename(args.image), kind, len(offs)))
        for i, o in enumerate(offs):
            print("  bank%02d file offset 0x%06X" % (i, o))
        return 0
    if not args.out:
        ap.error("--out is required unless --list is used")
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "wb") as fh:
        fh.write(flat)
    print("%s: %s -> %s (%d banks)" % (os.path.basename(args.image), kind,
                                       args.out, len(offs)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
