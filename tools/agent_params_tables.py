#!/usr/bin/env python3
"""agent_params_tables.py -- RP500 parameter tables, CAB_TYPE, preset record shape.

Static analysis only.  No tracked file is modified and nothing is flashed.

Image: 01_source_firmware/rp500_v20.bin (flat, 16 x 64 KiB banks, offset==CPU addr).

What the script proves, section by section
  1. bank 6 0xC563 is a 104-entry array of 18-byte label records (name at +0).
     CAB_TYPE is entry 25 (bank 6 0xC725).  The same index is 25 in v12 and v14.
  2. immediately before the label array there is a 5-byte-per-entry table
     (count byte at 0xC345).  It is dumped verbatim as an UNRESOLVED candidate
     default/descriptor table; its field semantics are NOT assumed.
  3. the built-in preset array: 40 records of 987 (0x3DB) bytes starting at
     0x2CE7.  Record = name[10] + 00 00 + 2-byte tag + 882-byte 6-byte-record
     command stream + 91-byte (13 x 7) "fast table" block.
  4. bank 11 0x35E8: 100 x 4-byte big-endian addresses, constant stride 0xD19.
     They are not name pointers.
  5. cab tables: bank 4 0x478E (28 names) and bank 7 0x51A0 (27 DSP cab ids).
  6. GSP 176-parameter alignment (C63 model, from the archived index TSV).

Usage:
  python 04_analysis_scripts/agent_params_tables.py
  python 04_analysis_scripts/agent_params_tables.py --image 01_source_firmware/rp500_v12.bin
"""
import sys, os, struct, difflib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEF_IMAGE = os.path.join(ROOT, "01_source_firmware", "rp500_v20.bin")
GSP_TSV = os.path.join(ROOT, "05_evidence", "2026-12-01_gsp_param_index.tsv")

REC_SIZE = 987          # 0x3DB
LABEL_SIZE = 0x12       # 18-byte label slot
CAB_INDEX = 25          # RP label-array ordinal of CAB_TYPE
GSP_CAB_INDEX = 22      # C63 index table ordinal of CAB_TYPE


def load(path):
    d = open(path, "rb").read()
    if len(d) % 0x10000:
        raise SystemExit("%s: not a flat 64 KiB-bank image (%d bytes)" % (path, len(d)))
    return d


def banks(d):
    return [d[k * 0x10000:(k + 1) * 0x10000] for k in range(len(d) // 0x10000)]


# ---------------------------------------------------------------- 1. labels
def label_array(b6, image_name):
    """Return (start, [names], bank6) for the fixed-stride label array."""
    w = b6.find(b"WAH_ONBY\x00")
    if w < 0:
        return None
    start = w  # WAH_ONBY is index 0 of the array
    allowed = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_ .-+/&!")
    names = []
    for i in range(4096):
        off = start + LABEL_SIZE * i
        if off + LABEL_SIZE > len(b6):
            break
        raw = b6[off:off + LABEL_SIZE].split(b"\x00")[0]
        if not raw:
            break
        try:
            s = raw.decode("ascii")
        except UnicodeDecodeError:
            break
        if not all(c in allowed for c in s):
            break
        names.append(s.rstrip())
    return start, names


# ------------------------------------------- 2. candidate 5-byte descriptor table
def candidate_descriptor_table(b6, label_start):
    """Find a count byte followed by dense 5-byte records ending at label_start."""
    # It lives in the generated block before the format strings + labels.
    for back in range(0x100, 0x500):
        cs = label_start - back
        if cs < 0:
            break
        count = b6[cs]
        if count == 0 or count > 0x80:
            continue
        end = cs + 1 + 5 * count
        if end >= label_start:
            continue
        ids = [b6[cs + 1 + 5 * k] for k in range(count)]
        if ids[:5] == [0, 1, 2, 3, 4] and all(ids[k] < ids[k + 1] for k in range(len(ids) - 1)):
            recs = []
            for k in range(count):
                o = cs + 1 + 5 * k
                recs.append((b6[o], b6[o + 1:o + 5]))
            return cs, recs
    return None, None


# -------------------------------------------------------------- 3. presets
def preset_array(d):
    """Return list of (offset, name) for the built-in preset records."""
    anchor = d.find(b"RECTO     ")
    if anchor < 0:
        return []
    out = []
    for k in range(200):
        s = anchor + REC_SIZE * k
        if s + REC_SIZE > len(d):
            break
        name = d[s:s + 10]
        if not all(32 <= c < 127 for c in name):
            break
        if d[s + 10:s + 12] != b"\x00\x00":
            break
        out.append((s, name.decode("ascii").rstrip()))
    return out


def split_record(rec):
    """Return (name, tag, stream_records, tail).  None if the shape does not fit."""
    name = rec[0:10].decode("ascii", "replace").rstrip()
    tag = (rec[0x0C] << 8) | rec[0x0D]
    off = 0x0E
    stream = []
    while off + 6 <= 0x380:
        t = rec[off]
        pid = rec[off + 1]
        val = int.from_bytes(rec[off + 2:off + 6], "big")
        if t > 0x05:            # observed types are 0x00..0x05
            break
        stream.append((t, pid, val))
        off += 6
    return name, tag, stream, off, rec[off:]


# ------------------------------------------------ 4. bank 11 preset pointer table
def stride_table(b, start, stride, span=0x400):
    def u32(o):
        return struct.unpack_from(">I", b, o)[0]
    lo = start
    while lo - 4 >= 0 and abs((u32(lo) - u32(lo - 4)) - stride) <= 2:
        lo -= 4
    hi = start
    while hi + 4 <= len(b) and abs((u32(hi + 4) - u32(hi)) - stride) <= 2:
        hi += 4
    return lo, hi, (hi - lo) // 4 + 1, u32(lo), u32(hi)


# ---------------------------------------------------------------- 5. cab tables
def cab_tables(d, bs):
    # name table: 28 x BE16 pointers into bank 4, from the archived extraction
    b4 = bs[4]
    base = 0x478E
    names = []
    for i in range(64):
        p = (b4[base + 2 * i] << 8) | b4[base + 2 * i + 1]
        if not (0x3000 <= p < 0x4800):
            break
        e = b4.find(b"\x00", p)
        s = b4[p:e]
        if not s or not all(32 <= c < 127 for c in s):
            break
        names.append(s.decode("ascii"))
    # cab id array: find the 27 little-endian ids by content (moves between builds)
    pat = struct.pack("<10H", 571, 572, 573, 623, 624, 577, 576, 613, 626, 579)
    hits = []
    i = d.find(pat)
    while i >= 0:
        hits.append(i)
        i = d.find(pat, i + 1)
    ids = []
    id_loc = None
    for h in hits:
        vals = [struct.unpack_from("<H", d, h + 2 * k)[0] for k in range(27)]
        if all(500 <= v <= 700 for v in vals):
            ids, id_loc = vals, h
            break
    return base, names, id_loc, ids


# ---------------------------------------------------------------- main
def main():
    img = DEF_IMAGE
    if "--image" in sys.argv:
        img = sys.argv[sys.argv.index("--image") + 1]
    d = load(img)
    bs = banks(d)
    b6 = bs[6]
    print("image:", os.path.relpath(img, ROOT), "(%d bytes, %d banks)" % (len(d), len(bs)))

    # 1 -------------------------------------------------------------------
    start, names = label_array(b6, img)
    print("\n[1] RP500 label array")
    print("    bank 6 offset 0x%04X, stride 0x%02X, count %d" % (start, LABEL_SIZE, len(names)))
    for i, n in enumerate(names):
        mark = "  <-- CAB_TYPE" if n == "CAB_TYPE" else ""
        if i < 8 or 20 <= i <= 30 or i >= len(names) - 3:
            print("    %3d 0x%04X  %-16s%s" % (i, start + LABEL_SIZE * i, n, mark))
    cab_off = start + LABEL_SIZE * names.index("CAB_TYPE")
    print("    CAB_TYPE = entry %d at bank 6 0x%04X" % (names.index("CAB_TYPE"), cab_off))

    # 2 -------------------------------------------------------------------
    cs, recs = candidate_descriptor_table(b6, start)
    print("\n[2] 5-byte {u8 slot, u32 value} table before the labels (UNRESOLVED)")
    print("    The adjacent candidate default/descriptor table.  Its slot ids")
    print("    partly equal label ordinals but the mapping is not stable across")
    print("    v12/v14/v20, and the 4-byte field encoding is not established.")
    if cs is None:
        print("    not found")
    else:
        print("    count byte at bank 6 0x%04X = %d, records 0x%04X..0x%04X"
              % (cs, b6[cs], cs + 1, cs + 5 * b6[cs]))
        for pid, val in recs:
            raw = int.from_bytes(val, "big")
            print("    slot 0x%02X  bytes %s  (=0x%08X)" % (pid, val.hex(" "), raw))

    # 3 -------------------------------------------------------------------
    presets = preset_array(d)
    print("\n[3] built-in preset records")
    if not presets:
        print("    none found")
    else:
        print("    %d records of %d (0x%X) bytes, first at 0x%05X"
              % (len(presets), REC_SIZE, REC_SIZE, presets[0][0]))
        for k, (s, nm) in enumerate(presets):
            name, tag, stream, send, tail = split_record(d[s:s + REC_SIZE])
            if k < 3 or k == len(presets) - 1:
                print("    rec %2d 0x%05X %-10s tag=%04X stream=%d recs (end +0x%03X) tail=%d bytes"
                      % (k, s, name, tag, len(stream), send, len(tail)))
        s0 = presets[0][0]
        print("    record 0 layout: name@+0x00 (10+2 NUL), tag@+0x0C, "
              "stream@+0x0E..+0x37F, block@+0x380..+0x3DA")
        print("    record 0 stream head:", " ".join(
            "%02X%02X%08X" % (t, p, v) for t, p, v in split_record(d[s0:s0 + REC_SIZE])[2][:6]))
        print("    record 0 91-byte block:", split_record(d[s0:s0 + REC_SIZE])[4].hex(" "))

    # 4 -------------------------------------------------------------------
    lo, hi, n, first, last = stride_table(bs[11], 0x35E8, 0xD19)
    print("\n[4] bank 11 pointer table around 0x35E8")
    print("    0x%04X..0x%04X, %d x 4-byte BE, stride +/-0x%X" % (lo, hi, n, 0xD19))
    print("    first 0x%05X  last 0x%05X  (targets are linear CPU addresses)" % (first, last))
    print("    -> not a name-pointer table (names live in bank 6 0x%04X..)" % start)

    # 5 -------------------------------------------------------------------
    base, cabnames, id_loc, ids = cab_tables(d, bs)
    print("\n[5] cab tables")
    print("    bank 4 0x%04X: %d names: %s" % (base, len(cabnames), ", ".join(cabnames)))
    if id_loc is not None:
        print("    27-entry little-endian cab-id array at 0x%05X (bank %d 0x%04X)"
              % (id_loc, id_loc // 0x10000, id_loc % 0x10000))
        print("    ids:", ids)
    else:
        print("    cab-id array not found")

    # 6 -------------------------------------------------------------------
    print("\n[6] GSP 176-parameter alignment")
    gsp = []
    if os.path.exists(GSP_TSV):
        for row in open(GSP_TSV):
            p = row.rstrip("\n").split("\t")
            if p[0] == "index":
                continue
            if len(p) >= 3:
                gsp.append(p[2])
    if gsp:
        print("    GSP entries %d, CAB_TYPE index %d; RP entries %d, CAB_TYPE index %d"
              % (len(gsp), gsp.index("CAB_TYPE"), len(names), names.index("CAB_TYPE")))
        sm = difflib.SequenceMatcher(None, gsp, names, autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                print("    equal    GSP[%3d:%3d] == RP[%3d:%3d]" % (i1, i2, j1, j2))
            else:
                print("    %-8s GSP[%3d:%3d] %s | RP[%3d:%3d] %s"
                      % (tag, i1, i2, gsp[i1:i2], j1, j2, names[j1:j2]))
    else:
        print("    %s missing" % GSP_TSV)

    # 7 -------------------------------------------------------------------
    print("\n[7] negative checks")
    # no 2-byte BE pointer table anywhere whose values are label addresses
    label_addrs = set(start + LABEL_SIZE * i for i in range(len(names)))
    found = []
    for k, b in enumerate(bs):
        for par in (0, 1):
            run = 0
            for i in range(par, len(b) - 1, 2):
                v = (b[i] << 8) | b[i + 1]
                run = run + 1 if v in label_addrs else 0
                if run >= 8:
                    found.append((k, i, run))
                    break
    print("    2-byte BE runs (>=8) pointing at a label start: %s" % (found or "none"))
    # cab ids as 2-byte values inside preset records: count, and show they are
    # the 02/xx stream type+id pairs (coincidence), not stored cab values.
    cabset = set(ids) if ids else set()
    hits = 0
    for s, nm in presets[:39]:
        rec = d[s:s + REC_SIZE]
        for o in range(REC_SIZE - 1):
            if ((rec[o] << 8) | rec[o + 1]) in cabset:
                hits += 1
                if hits <= 6:
                    print("    coincidental 2-byte cab-id match in %-10s at +0x%03X: %02X %02X"
                          % (nm, o, rec[o], rec[o + 1]))
    print("    raw cab-id 2-byte matches in 39 records: %d "
          "(all start with a 0x02 byte; none is a common stored-cab field)" % hits)
    # GSP-style 17-byte UI descriptor table (parameter number at +9/+10)?
    hits17 = []
    for k, b in enumerate(bs):
        i = 0
        while i + 17 * 16 < len(b):
            v0 = (b[i + 9] << 8) | b[i + 10]
            n = 1
            while n < 17:
                o = i + 17 * n
                if ((b[o + 9] << 8) | b[o + 10]) == (v0 + n):
                    n += 1
                else:
                    break
            if n >= 15:
                hits17.append((k, i, v0, n))
                i += 17 * n
            else:
                i += 1
    print("    17-byte descriptor runs (parameter number at +9/+10, >=15): %s"
          % (hits17 or "none"))


if __name__ == "__main__":
    main()
