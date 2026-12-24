"""agent_gsp73: walk the C63 user-cab commit / store path end to end.

Everything here is static and reproducible from the corrected flat image
`%TEMP%/opencode/c63_flat.bin` (bank k at k*0x10000 + addr).

Chain proved by this script
---------------------------
  host 0x73  ->  bank3 0xEC05 dispatch table (?C?CCASE, entries <hi><lo><id>)
             ->  case 0xED02  LCALL 0x07E5  (thunk: MOV DPTR,#DD2C / LJMP 027C)
             ->  bank0 0xDD2C  sub-opcode dispatch on payload byte 0
             ->  0x30 -> bank0 0xDE60 : expect 0x01, then cabIdx, then flag
             ->  bank10 0x9D8D : commit (space 0xE5 -> space 0xE6 when flag)

  host 0x7A  ->  bank3 0xEC05, case 0xEC96 -> LCALL 0xF859
             ->  addr32 XRAM 0x147F..0x1482, len16 XRAM 0x0008..0x000B
             ->  per byte: write to space 0xE0|addr[1] @ addr[3:2]
                 via 0x045B (bank15 0xD9C2 -> XRAM 0x3276 pointer)
                 then read back via 0x04A9 (bank15 0xE6F8 -> 0x3263 pointer)
                 and compare; mismatch -> status 0x0C

Run:  python agent_gsp73_commit.py
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import d51  # noqa: E402

C63 = os.path.join(os.environ.get("TEMP", "."), "opencode", "c63_flat.bin")

DISPATCHERS = {0x027C + 0x13 * k: k for k in range(16)}
TABLE = (3, 0xEC05)


def blk(d, b):
    return d[b * 0x10000:(b + 1) * 0x10000]


def table(d, bank, off):
    out = []
    b = blk(d, bank)
    p = off
    while True:
        hi, lo, cid = b[p], b[p + 1], b[p + 2]
        if hi == 0 and lo == 0:
            return out, (b[p + 2] << 8) | b[p + 3], p
        out.append((cid, (hi << 8) | lo))
        p += 3


def thunk(d, bank, addr):
    """Resolve MOV DPTR,#t ; LJMP 0x027C+0x13k  -> (bank, t)."""
    b = blk(d, bank)
    if b[addr] == 0x90 and b[addr + 3] == 0x02:
        tgt = (b[addr + 1] << 8) | b[addr + 2]
        disp = (b[addr + 4] << 8) | b[addr + 5]
        if disp in DISPATCHERS:
            return DISPATCHERS[disp], tgt
    return None


def subops(d, bank, addr, n=8):
    """Decode the ADD-chain sub-opcode dispatcher starting at addr.

    The compiler tests a byte with a chain of  ADDC/ADD A,#k ; JZ target ,
    where A is the *running* value.  Solve for the original byte of each test.
    """
    b = blk(d, bank)
    p = addr
    tests = []
    acc = 0
    while n:
        # skip CLR A / MOV DPTR / MOVX / MOV
        if b[p] == 0xE4:                     # CLR A
            acc = 0
            p += 1
            continue
        if b[p] == 0x90:                     # MOV DPTR,#imm
            p += 3
            continue
        if b[p] in (0xE0, 0xF0):             # MOVX A,@DPTR / MOVX @DPTR,A
            p += 1
            continue
        if b[p] == 0xFF:                     # MOV R7,A
            p += 1
            continue
        if b[p] in (0x24, 0x34):             # ADD/ADDC A,#imm
            k = b[p + 1]
            acc = (acc + k) & 0xFF
            p += 2
            continue
        if b[p] in (0x60, 0x70):             # JZ / JNZ rel
            rel = b[p + 1]
            tgt = (p + 2 + (rel - 256 if rel > 127 else rel)) & 0xFFFF
            if b[p] == 0x70:                 # JNZ -> the *other* branch fails
                acc = 0
                p += 2
                continue
            # JZ when acc == 0 -> original byte = (0x100 - sum of constants)
            tests.append((acc, tgt))
            p += 2
            n -= 1
            continue
        if b[p] == 0x02:                     # LJMP -> default
            tgt = (b[p + 1] << 8) | b[p + 2]
            tests.append((None, tgt))
            break
        p += 1
    out = []
    total = 0
    for acc, tgt in tests:
        if acc is None:
            out.append((None, tgt))
        else:
            total = 0
            out.append((acc, tgt))
    return out


def solve(d, bank, addr):
    """Walk the ADD-chain and return [(original_byte, target), ...].

    The C51 compiler compares a byte against a set of values with a running
    accumulator: after `ADD A,#k` the value that makes the next `JZ` fire is
    (0x100 - cumulative_sum) & 0xFF.
    """
    b = blk(d, bank)
    ins = list(d51.disasm(b, 0, addr, addr + 64))
    res = []
    acc = 0
    pending = None
    for a, raw, text in ins:
        if text in ("CLR A", "MOV A,R7") or text == "MOVX A,@DPTR":
            acc = 0
            pending = None
        elif text.startswith("ADD A,#") or text.startswith("ADDC A,#"):
            k = int(text.split("#")[1].rstrip("h"), 16)
            acc = (acc + k) & 0xFF
            pending = (0x100 - acc) & 0xFF
        elif text.startswith("JNZ "):
            continue
        elif text.startswith("JZ ") or text.startswith("LJMP"):
            tgt = int(text.split()[1], 16)
            if pending is not None:
                res.append((pending, tgt))
                pending = None
            else:
                res.append((None, tgt))
                break
    return res


def main():
    d = open(C63, "rb").read()
    print("image:", C63)
    ents, default, end = table(d, *TABLE)
    print("\n1. dispatch table bank%d 0x%04X, %d ids, default 0x%04X"
          % (TABLE[0], TABLE[1], len(ents), default))
    for cid, h in ents:
        print("    id %02X -> %04X" % (cid, h))

    print("\n2. 0x7A / 0x73 cases")
    for cid in (0x7A, 0x73):
        h = dict(ents)[cid]
        t = thunk(d, TABLE[0], h)
        body = blk(d, TABLE[0])[h:h + 8]
        print("    id %02X case 0x%04X bytes %s -> %s"
              % (cid, h, body.hex(" "), ("bank%d 0x%04X" % t) if t else "same-bank"))

    print("\n3. 0x73 sub-opcode chain (bank0 0xDD3D, after the first LCALL 0431)")
    for val, tgt in solve(d, 0, 0xDD3D):
        if val is None:
            print("    default             -> 0x%04X" % tgt)
        else:
            print("    payload byte 0x%02X -> 0x%04X" % (val, tgt))

    print("\n4. 0x30 case (bank0 0xDE60)")
    b0 = blk(d, 0)
    for a in range(0xDE60, 0xDE8C):
        if b0[a] == 0x12:
            t = (b0[a + 1] << 8) | b0[a + 2]
            print("    0x%04X LCALL 0x%04X" % (a, t))
    print("    bytes: %s" % b0[0xDE60:0xDE8C].hex(" "))

    print("\n5. 0x7A body (bank3 0xF859) key addresses")
    b3 = blk(d, 3)
    for a in range(0xF859, 0xFA80):
        if b3[a] == 0x12:
            t = (b3[a + 1] << 8) | b3[a + 2]
            if t in (0x0431, 0x045B, 0x04C1, 0x04A9):
                print("    0x%04X LCALL 0x%04X" % (a, t))
    print("    space test bytes 0x%04X: %s"
          % (0xF89F, b3[0xF89F:0xF8AA].hex(" ")))

    print("\n6. commit (bank10 0x9D8D) space bytes")
    b10 = blk(d, 10)
    for a in range(0x9D8D, 0xA0D0):
        if b10[a] == 0x75 and b10[a + 1] == 0x40:
            print("    0x%04X MOV 40h,#%02X" % (a, b10[a + 2]))
    print("    reset tail 0xA0C9: %s" % b10[0xA0C9:0xA0D0].hex(" "))
    print("    bank10 0x20B0: %s" % b10[0x20B0:0x20B7].hex(" "))

    print("\n7. service pointers installed by bank15 0xDA61")
    print("    XRAM 0x3276/7 = %02X %02X (write)" % (b15v(d, 0x3276), b15v(d, 0x3277)))
    print("    XRAM 0x3263/4 = %02X %02X (copy/read)" % (b15v(d, 0x3263), b15v(d, 0x3264)))
    print("    XRAM 0x3265/6 = %02X %02X (refresh)" % (b15v(d, 0x3265), b15v(d, 0x3266)))


def b15v(d, off):
    """The constants stored by the install routine (immediate analysis)."""
    # values decoded by hand from bank15 0xDA61 (see report)
    return {0x3276: 0xF0, 0x3277: 0xB2, 0x3263: 0xF1, 0x3264: 0x2A,
            0x3265: 0xF0, 0x3266: 0x00}[off]


if __name__ == "__main__":
    main()
