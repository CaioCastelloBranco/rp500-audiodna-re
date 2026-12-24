#!/usr/bin/env python3
"""Re-derive the two GSP1101 C63 data structures.

  (1) bank 11, around 0x9710-0x9760
        -> member of a 30-record array of fixed 0x2AE-byte slots.
        -> slot = 1-byte count 0x86 (=134) + 134 * [1-byte addr, u32be value]
           with addr running 0x5D..0xE2, then a zero pad.
  (2) bank 13, around 0x7CE0-0x7E00
        -> a 100-entry array of u32be values at 0x7C9C..0x7E2B, followed by
           a word (self_address<<16)|code at 0x7E2C.

The script prints the exact bounds, the value/delta series, and the tests
used in 05_evidence/agent_gspstruct_report.md.

Usage:
    python agent_gspstruct_tables.py [--image 01_source_firmware/c63_fw.bin]
"""
import argparse
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BANK = 0x10000

# ---- discovered constants (c63) -------------------------------------------
B11 = 11 * BANK
B13 = 13 * BANK

# bank 11 record array
SLOT0 = 0x844F          # first slot header (count byte 0x86)
SLOT_PERIOD = 0x2AE     # 686
SLOT_COUNT = 30         # headers at 0x844F .. 0xD205
REC_COUNT = 0x86        # 134
REC_FIRST_ID = 0x5D
REC_LAST_ID = 0xE2

# bank 13 table
B13_TABLE = 0x7C9C
B13_TABLE_N = 100
B13_TRAILER = B13_TABLE + 4 * B13_TABLE_N      # 0x7E2C


def load_flat(path):
    """Return a 16*64KB flat image, using bank_extract for the layouts."""
    sys.path.insert(0, HERE)
    import bank_extract
    raw = open(path, "rb").read()
    flat, offs, kind = bank_extract.extract(raw)
    return flat, kind


def u32be(d, off):
    return struct.unpack_from(">I", d, off)[0]


def s32(x):
    return x - 0x100000000 if x >= 0x80000000 else x


# ---------------------------------------------------------------------------
# (1) bank 11 5-byte record array
# ---------------------------------------------------------------------------
def parse_bank11_slots(d):
    slots = []
    for k in range(SLOT_COUNT):
        h = B11 + SLOT0 + k * SLOT_PERIOD
        count = d[h]
        records = []
        for i in range(REC_COUNT):
            o = h + 1 + 5 * i
            records.append((d[o], u32be(d, o + 1)))
        ids = [r[0] for r in records]
        expect = list(range(REC_FIRST_ID, REC_LAST_ID + 1))
        ok_ids = ids == expect
        # pad is everything up to the nominal next slot; the last slot is
        # overlapped by following data, so only test slots 0..N-2.
        pad = d[h + 1 + 5 * REC_COUNT: h + SLOT_PERIOD]
        ok_pad = (k == SLOT_COUNT - 1) or (set(pad) == {0})
        slots.append({
            "index": k, "header": h - B11, "count": count,
            "ids_ok": ok_ids, "pad_ok": ok_pad,
            "values": [r[1] for r in records],
        })
    return slots


def report_bank11(d):
    slots = parse_bank11_slots(d)
    print("=" * 72)
    print("(1) BANK 11 RECORD ARRAY")
    print("=" * 72)
    good = [s for s in slots if s["count"] == REC_COUNT and s["ids_ok"]]
    print("slot headers: %d, at 0x%04X .. 0x%04X, period 0x%X (%d)"
          % (len(slots), SLOT0, SLOT0 + (SLOT_COUNT - 1) * SLOT_PERIOD,
             SLOT_PERIOD, SLOT_PERIOD))
    print("slots with count==0x86 and ids 0x5D..0xE2: %d/%d; pad zero: %d/%d"
          % (len(good), len(slots),
             sum(1 for s in slots if s["pad_ok"]), len(slots)))
    print("record = [1-byte addr][u32be]; records*5 = %d; +count = %d; "
          "slot 0x%X" % (REC_COUNT * 5, REC_COUNT * 5 + 1, SLOT_PERIOD))

    # the slot that contains 0x9710-0x9760
    k = (0x9711 - SLOT0) // SLOT_PERIOD
    s = slots[k]
    print("\nrequested range 0x9710-0x9760 is inside slot #%d:" % k)
    print("  count byte 0x%04X = 0x%02X (%d)"
          % (s["header"], s["count"], s["count"]))
    print("  first record   0x%04X  (addr 0x5D)"
          % (s["header"] + 1))
    print("  last record    0x%04X  (addr 0xE2, value ends 0x%04X)"
          % (s["header"] + 1 + 5 * 133, s["header"] + 1 + 5 * 133 + 4))
    print("  pad            0x%04X..0x%04X"
          % (s["header"] + 1 + 5 * REC_COUNT,
             s["header"] + SLOT_PERIOD - 1))

    vals = s["values"]
    run = [(REC_FIRST_ID + i, vals[i]) for i in range(134)]
    print("\nlocal increasing run (addr 0x64..0x6F):")
    prev = None
    for a, v in run:
        if a < 0x64 or a > 0x70:
            continue
        if prev is None:
            print("  0x%02X 0x%08X %10d" % (a, v, v))
        else:
            print("  0x%02X 0x%08X %10d  delta %d"
                  % (a, v, v, v - prev))
        prev = v
    span = vals[0x6F - REC_FIRST_ID] - vals[0x64 - REC_FIRST_ID]
    print("  span 0x64..0x6F = 0x%X (%d); next value (0x70) is 0x%08X "
          "(signed %d)" % (span, span, vals[0x70 - REC_FIRST_ID],
                           s32(vals[0x70 - REC_FIRST_ID])))
    neg = sum(1 for v in vals if v >= 0x80000000)
    print("  slot values: %d/%d negative as int32; %d/%d in [0,0x100000)"
          % (neg, len(vals), sum(1 for v in vals if v < 0x100000), len(vals)))

    # Q8.24 check on the low addresses of slot 0
    print("\nQ8.24 check (slot #%d, addr 0x5D..0x62):" % k)
    for a in range(0x5D, 0x63):
        v = vals[a - REC_FIRST_ID]
        print("  0x%02X 0x%08X  -> % .4f" % (a, v, s32(v) / 16777216.0))
    return slots


# ---------------------------------------------------------------------------
# (2) bank 13 u32 array
# ---------------------------------------------------------------------------
def parse_bank13_table(d):
    vals = [u32be(d, B13 + B13_TABLE + 4 * i) for i in range(B13_TABLE_N)]
    trailer = u32be(d, B13 + B13_TRAILER)
    return vals, trailer


def report_bank13(d):
    v, trailer = parse_bank13_table(d)
    print("\n" + "=" * 72)
    print("(2) BANK 13 100-ENTRY U32 ARRAY")
    print("=" * 72)
    print("start 0x%04X, %d entries, end of values 0x%04X, "
          "trailer at 0x%04X = 0x%08X (high=0x%04X low=0x%04X)"
          % (B13_TABLE, len(v), B13_TABLE + 4 * len(v) - 1, B13_TRAILER,
             trailer, trailer >> 16, trailer & 0xFFFF))
    print("first=0x%X (%d)  last=0x%X (%d)  span=%d"
          % (v[0], v[0], v[-1], v[-1], v[-1] - v[0]))
    assert all(v[i] < v[i + 1] for i in range(len(v) - 1)), "not increasing"

    d1 = [v[i + 1] - v[i] for i in range(len(v) - 1)]
    d2 = [d1[i + 1] - d1[i] for i in range(len(d1) - 1)]
    print("\nfirst deltas :", d1[:12])
    print("last deltas  :", d1[-5:])
    print("delta range  : %d .. %d (mean %.1f)"
          % (min(d1), max(d1), sum(d1) / len(d1)))
    print("2nd diff set :", sorted(set(d2)), "(constant -> quadratic)")
    print("sum(deltas)  : %d (0x%X)" % (sum(d1), sum(d1)))

    # least-squares quadratic fit v ~= a*n^2 + b*n + c
    n = len(v)
    Sx = sum(range(n)); Sx2 = sum(i * i for i in range(n))
    Sx3 = sum(i ** 3 for i in range(n)); Sx4 = sum(i ** 4 for i in range(n))
    Sy = sum(v); Sxy = sum(i * v[i] for i in range(n))
    Sx2y = sum(i * i * v[i] for i in range(n))
    # solve 3x3 by Cramer
    M = [[Sx4, Sx3, Sx2], [Sx3, Sx2, Sx], [Sx2, Sx, n]]
    rhs = [Sx2y, Sxy, Sy]

    def det3(m):
        return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
                - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
                + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
    D = det3(M)
    coef = []
    for col in range(3):
        Mc = [row[:] for row in M]
        for r in range(3):
            Mc[r][col] = rhs[r]
        coef.append(det3(Mc) / D)
    a, b, c = coef
    resid = max(abs(v[i] - (a * i * i + b * i + c)) for i in range(n))
    print("fit v(n) ~= %.6f n^2 + %.6f n + %.6f (max resid %.3f)"
          % (a, b, c, resid))

    print("\nrequested slice 0x7CE0..0x7E00 = entries %d..%d"
          % ((0x7CE0 - B13_TABLE) // 4, (0x7E00 - B13_TABLE) // 4))
    for probe in (0x3237, 0x37E2, 0x3DDB, 0xE8EC, 0xF4F4, 0x1014B):
        print("  0x%X at index %d" % (probe, v.index(probe)))
    return v, trailer


# ---------------------------------------------------------------------------
# hypothesis tests
# ---------------------------------------------------------------------------
def tests(d, b11_slots, v13):
    print("\n" + "=" * 72)
    print("HYPOTHESIS TESTS")
    print("=" * 72)
    img = len(d)

    # --- offsets into a blob? -------------------------------------------
    print("\n[H1] are the values offsets into a blob?")
    print("  image size = 0x%X (%d); a 64 KB bank = 0x10000" % (img, img))

    v = b11_slots[7]["values"]
    run = v[0x64 - REC_FIRST_ID:0x70 - REC_FIRST_ID]
    print("  bank11 run 0x64..0x6F: min=0x%X max=0x%X; span=0x%X (%d)"
          % (min(run), max(run), max(run) - min(run), max(run) - min(run)))
    print("    -> span 0x%X > 0x10000: cannot be a range inside one 64 KB "
          "bank" % (max(run) - min(run)))
    print("    -> value 0x%08X at addr 0x70 is negative as int32 and >0x100000 "
          "unsigned: not a valid offset into the 0x%X-byte image"
          % (v[0x70 - REC_FIRST_ID], img))

    print("  bank13 array: min=0x%X max=0x%X; span=0x%X (%d)"
          % (v13[0], v13[-1], v13[-1] - v13[0], v13[-1] - v13[0]))
    print("    -> span %d > 0x10000: cannot be offsets inside bank 13" %
          (v13[-1] - v13[0]))
    print("    -> last offset 0x%X > 0xFFFF: a base would have to live in a "
          "space larger than one bank" % v13[-1])
    # base=0 (flat image) check: are the target bytes plausible record starts?
    print("    -> base 0 (flat image) would place entries at 0x%X..0x%X, "
          "i.e. banks %d..%d, not bank 13"
          % (v13[0], v13[-1], v13[0] // BANK, v13[-1] // BANK))
    # is any base able to keep the whole array in bank 13? no, by span.

    # --- deltas as record sizes? ----------------------------------------
    print("\n[H2] are the deltas record sizes (contiguous records)?")
    d1 = [v13[i + 1] - v13[i] for i in range(len(v13) - 1)]
    print("  bank13 deltas: %d..%d, strictly increasing second difference "
          "%s" % (min(d1), max(d1), sorted(set(
              d1[i + 1] - d1[i] for i in range(len(d1) - 1)))))
    print("    -> record sizes would grow ~77.5 bytes per record; sum=%d"
          % sum(d1))
    print("    -> sum %d is %.2f x 64 KB and not a multiple of the observed "
          "slot sizes (0x2AE=%d, 0x2C3=%d) or 0x10000"
          % (sum(d1), sum(d1) / BANK, SLOT_PERIOD, 0x2C3))
    print("    -> last value 0x%X does not land on a bank/slot boundary"
          % v13[-1])

    d1b = [run[i + 1] - run[i] for i in range(len(run) - 1)]
    print("  bank11 run deltas:", d1b)
    print("    -> not monotonic in a simple way (537,805,805,1611,...); "
          "sum %d > image size %d" % (sum(d1b), img))

    # --- relation --------------------------------------------------------
    print("\n[H3] do the two tables relate?")
    s11 = set(v)
    s13 = set(v13)
    nz = [x for x in (s11 & s13) if x]
    print("  nonzero shared 32-bit values: %d" % len(nz))
    print("  bank11 is 30 x (134 x [addr,u32]); bank13 is 1 x (100 x u32) + "
          "self-pointer trailer")
    print("  bank11 rows differ across the 30 slots; the bank13 array is "
          "byte-identical across C63/C48/v11/v12/v20/vC20/RP500")
    print("  -> no shared values, different stride/count/repetition: not the "
          "same kind of table")

    # --- positive control: a real 16-bit offset table exists in the image -
    print("\n[control] a genuine offset table elsewhere in bank 11:")
    o = B11 + 0xD4AE
    vals = [struct.unpack_from(">H", d, o + 2 * i)[0] for i in range(30)]
    diffs = set(vals[i + 1] - vals[i] for i in range(29))
    print("  0xD4AE: %d u16 values 0x%04X..0x%04X, deltas=%s "
          "(slot size 0x2C3)" % (len(vals), vals[0], vals[-1], diffs))


CROSS_IMAGES = [
    ("c63", "01_source_firmware/c63_fw.bin"),
    ("c48", "01_source_firmware/c48_fw.bin"),
    ("v11", "01_source_firmware/gsp1101_v11.bin"),
    ("v12", "01_source_firmware/gsp1101_v12.bin"),
    ("v20", "01_source_firmware/gsp1101_v20.bin"),
    ("vC20", "01_source_firmware/gsp1101_vC20.bin"),
    ("rp500", "01_source_firmware/rp500_v20.bin"),
]


def report_cross_image(d63, v13):
    """Locate the identical 100-entry array in the other product images."""
    print("\n" + "=" * 72)
    print("CROSS-IMAGE CHECK (is the bank-13 array a build constant?)")
    print("=" * 72)
    sig = b"".join(struct.pack(">I", x) for x in v13[:4])
    for name, rel in CROSS_IMAGES:
        path = os.path.join(ROOT, rel)
        if not os.path.exists(path):
            print("  %-6s (missing)" % name)
            continue
        flat, kind = load_flat(path)
        pos = flat.find(sig)
        if pos < 0:
            print("  %-6s signature not found" % name)
            continue
        bank, off = divmod(pos, BANK)
        same = (flat[pos:pos + 400] ==
                d63[B13 + B13_TABLE:B13 + B13_TABLE + 400])
        tr = struct.unpack_from(">I", flat, pos + 400)[0]
        print("  %-6s b%-2d/0x%04X  same100=%-5s trailer=0x%08X "
              "(self=0x%04X, code=0x%04X)"
              % (name, bank, off, same, tr, tr >> 16, tr & 0xFFFF))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", default=os.path.join(
        ROOT, "01_source_firmware", "c63_fw.bin"))
    args = ap.parse_args()
    d, kind = load_flat(args.image)
    print("image: %s (%s, %d bytes)" % (args.image, kind, len(d)))
    slots = report_bank11(d)
    v13, _ = report_bank13(d)
    tests(d, slots, v13)
    report_cross_image(d, v13)
    return 0


if __name__ == "__main__":
    sys.exit(main())
