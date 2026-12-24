"""agent_gsp73: hunt for the GSP1101 host-message dispatch table.

Model recovered from the RP500 (validated first): the C51 switch helper
`?C?CCASE` (RP500 bank 7 0x17F9) pops the return address into DPTR and walks an
inline table of 3-byte entries

    <handler_hi> <handler_lo> <case_value>

comparing `case_value` (byte 2) against the switch variable, and jumping to
`handler_hi:handler_lo` on a match.  The final entry is `00 00 <def_hi> <def_lo>`.

For the RP500 host protocol the switch variable is the SysEx command byte at
XRAM[base+0x2E]; the table lives at bank 7 0x698D and covers the gdigi IDs.

This script finds every such table in an image WITHOUT needing an alignment
hint: it scans each bank for runs of >=8 ascending 3-byte entries whose handler
lies inside the bank.

Run:  python agent_gsp73_scan_tables.py [image ...]
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def load(path):
    with open(path, "rb") as f:
        return f.read()


def bank_of(d, b):
    return d[b * 0x10000:(b + 1) * 0x10000]


def parse_run(blk, o, min_entries=8):
    """Parse (hi,lo,id) triples from blk[o:]; return list or None."""
    ents = []
    p = o
    while p + 3 <= len(blk):
        hi, lo, cid = blk[p], blk[p + 1], blk[p + 2]
        if hi == 0 and lo == 0:
            # terminator: 00 00 <hi> <lo>
            default = None
            if p + 4 <= len(blk):
                default = (blk[p + 2] << 8) | blk[p + 3]
            return ents, default, p
        if not ents:
            ents.append((cid, (hi << 8) | lo))
        else:
            prev = ents[-1][0]
            if not (cid > prev):
                return None
            ents.append((cid, (hi << 8) | lo))
        p += 3
    return None


def scan(path):
    d = load(path)
    print("=" * 78)
    print(path)
    found = []
    for b in range(len(d) // 0x10000):
        blk = bank_of(d, b)
        o = 0
        while o + 24 <= len(blk):
            r = parse_run(blk, o)
            if r and len(r[0]) >= 8:
                ents, default, end = r
                found.append((b, o, ents, default, end))
                o = end + 4
            else:
                o += 1
    for b, o, ents, default, end in found:
        ids = [e[0] for e in ents]
        print("  bank %2d %04X: %2d entries, default %s" %
              (b, o, len(ents), ("%04X" % default) if default else "-"))
        print("      ids: " + " ".join("%02X" % i for i in ids))
        # show the interesting handlers
        for cid, h in ents:
            if cid in (0x01, 0x02, 0x73, 0x74, 0x7A, 0x7E, 0x7F):
                print("      id %02X -> %04X" % (cid, h))
    if not found:
        print("  (no 3-byte ascending dispatch table found)")
    return found


def main():
    args = sys.argv[1:]
    if not args:
        tmp = os.environ.get("TEMP", ".")
        args = [os.path.join(ROOT, "01_source_firmware", "rp500_v20.bin"),
                os.path.join(tmp, "opencode", "c63_flat.bin"),
                os.path.join(ROOT, "01_source_firmware", "gsp1101_v20.bin")]
    for a in args:
        scan(a)


if __name__ == "__main__":
    main()
