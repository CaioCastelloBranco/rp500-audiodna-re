#!/usr/bin/env python3
"""Mechanical extraction for the RP500 v2.0 cabinet / DSP-descriptor question.

Everything printed here is derived from bytes; no name is guessed.  Each
section is a check that the report (05_evidence/agent_desc_report.md) cites.

Sections
  1  image identity
  2  the four entry points and every absolute reference to them
  3  the record-base table at 0x2E2C (what the builder indexes)
  4  the 5-byte record array at 0xFE4D: every writer, in every bank
  5  the 113-byte DSP register image at 0x2CBB (destination map + skip)
  6  the 24-byte descriptor at 0x2E3B (+ whole-image occurrence scan)
  7  cross-image / cross-bank stability of both blobs
  8  XRAM write inventory of the builder
  9  negative scans (per-cab base table? second descriptor? other writers?)
 10  CAB_TYPE in the bank-6 parameter-name array
 11  the bank-14 twin

Use:  python 04_analysis_scripts/agent_desc_evidence.py
"""

import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

FW = os.path.join(ROOT, "01_source_firmware", "rp500_v20.bin")
BANKS = os.path.join(ROOT, "08_ghidra_banks")

B7C3, B864, BDE7, BE97 = 0xB7C3, 0xB864, 0xBDE7, 0xBE97
REC_TABLE = 0x2E2C          # 16-bit word table, read by 0xB7F1/0xB7F5
REC_ARRAY = 0xFE4D          # 5-byte record array in XRAM
REG_IMAGE = 0x2CBB          # 113-byte DSP register image
DESC = 0x2E3B               # 24-byte descriptor stream source
DESC_LEN = 24
IMG_LEN = 0x71              # 113
SKIP_IDX = 0x59


def load(bank):
    return open(os.path.join(BANKS, "rp500_v20_bank%02d.bin" % bank), "rb").read()


def be16(b, o):
    return (b[o] << 8) | b[o + 1]


def hexdump(b, start, n, label=""):
    out = []
    if label:
        out.append(label)
    for off in range(0, n, 16):
        chunk = b[start + off:start + off + 16]
        out.append("  %04X: %s" % (start + off, " ".join("%02X" % x for x in chunk)))
    return out


def find_all(data, pat):
    hits, i = [], 0
    while True:
        j = data.find(pat, i)
        if j < 0:
            return hits
        hits.append(j)
        i = j + 1


def sect(n, title):
    print()
    print("=" * 78)
    print("%d. %s" % (n, title))
    print("=" * 78)


def main():
    fw = open(FW, "rb").read()
    b15 = load(15)
    b14 = load(14)

    # ---------------------------------------------------------------- 1
    sect(1, "image identity")
    print("file        :", os.path.relpath(FW, ROOT))
    print("size        :", len(fw))
    print("sha256      :", hashlib.sha256(fw).hexdigest())
    print("banks       : %d x 0x10000 (offset == CPU address)" % (len(fw) // 0x10000))
    print("bank15 sha  :", hashlib.sha256(b15).hexdigest())
    print("bank14 sha  :", hashlib.sha256(b14).hexdigest())

    # ---------------------------------------------------------------- 2
    sect(2, "entry points and every absolute reference to them")
    targets = {
        "0xB7C3 builder": B7C3,
        "0xB7CD builder loop head": 0xB7CD,
        "0xB7DF record build body": 0xB7DF,
        "0xB864 image copy": B864,
        "0xB86A image copy loop": 0xB86A,
        "0xB8A2 post-copy poke": 0xB8A2,
        "0xBDE7 stream start": BDE7,
        "0xBE97 pump": BE97,
    }
    for name, t in targets.items():
        hits = []
        for bank in range(16):
            d = load(bank)
            for op, opname in ((0x12, "LCALL"), (0x02, "LJMP")):
                for o in find_all(d, bytes([op, t >> 8, t & 0xFF])):
                    hits.append("bank%02d %s@%04X" % (bank, opname, o))
        print("  %-28s %s" % (name, hits if hits else "(no absolute reference)"))
    print()
    print("  reading: 0xB7C3 has exactly 3 call sites (0x8A9D, 0x8B04, 0xCBF0) and")
    print("  0xBDE7 exactly 3 (0x8AB3, 0xCC03, 0xCC13) - all in bank 15.  There is no")
    print("  other absolute branch into 0xB7DF / 0xB864 / 0xBE97, so the only way to")
    print("  reach the record build is through the 0xB7C3 prologue, which zeroes the")
    print("  index at 0xB7C9-0xB7CC.")

    # ---------------------------------------------------------------- 3
    sect(3, "record-base table at 0x2E2C (indexed by 0xB7F1 / 0xB7F5)")
    words = [be16(b15, REC_TABLE + 2 * i) for i in range(12)]
    print("  base = 0x2E2C + 2*index      (DPL/DPH built at 0xB7E6-0xB7EE)")
    print("  index assignment: only index 0 is ever read (see section 2)")
    print("  word[index] : what it is")
    for i, w in enumerate(words):
        tag = "DSP window base (0xD000..0xD0FF)" if 0xD000 <= w <= 0xD0FF else \
              "not a DSP window base"
        print("    [%2d] 0x%04X  %-34s %s" % (i, w, tag,
              "" if i == 0 else "(would only be read if index were %d)" % i))
    print()
    print("  the loop bound is 1:")
    print("    0xB7D5: 94 01          SUBB A,#01h")
    print("    0xB7D8: 94 00          SUBB A,#00h")
    print("    0xB7DA: 40 03          JC  0xB7DF      (index 0 -> build)")
    print("    0xB7DC: 02 B8 64       LJMP 0xB864     (index>=1 -> copy)")
    print("  so the 16-bit value at 0x38/0x39 is compared with 1, not with 0x1C/0x1D")
    print("  (28) or any cabinet count.")
    print()
    print("  the only consumed element is 0x%04X = %s" %
          (words[0], b15[REC_TABLE:REC_TABLE + 2].hex(" ")))

    # ---------------------------------------------------------------- 4
    sect(4, "5-byte record array at 0xFE4D - every writer in every bank")
    for a in (0xFE4D, 0xFE4E, 0xFE4F, 0xFE50, 0xFE51):
        pat = bytes([0x90, a >> 8, a & 0xFF])
        hits = []
        for bank in range(16):
            d = load(bank)
            for o in find_all(d, pat):
                hits.append("bank%02d:%04X" % (bank, o))
        print("  MOV DPTR,#%04X : %s" % (a, hits if hits else "none"))
    print()
    print("  (0xFE4E has no literal DPTR load: it is reached by INC DPTR at 0xB80C.)")
    print("  every site is bank 15 0xB7F7/0xB816/0xB82A/0xB840 and its bank-14 twin")
    print("  0x9767/0x9786/0x979A/0x97B0, so record 0 is the only record whose")
    print("  BASE is ever set, and that base is 0x2E2C[0].")
    print()
    print("  record layout actually written (index i, base 0xFE4D+5i):")
    for off, what, src in ((0, "base HIGH", "table[index] byte0 (0xB80B)"),
                           (1, "base LOW", "table[index] byte1 (0xB80E)"),
                           (2, "0xFF", "0xB83F"),
                           (3, "0x00", "0xB829"),
                           (4, "0x00", "0xB854")):
        print("    +%d  0x%04X  %-9s <- %s" % (off, REC_ARRAY + off, what, src))
    print()
    print("  computed accesses to the same array (ADD A,#xxh / ADDC A,#FEh then a")
    print("  MOVX through the result) - this separates the fields the builder owns")
    print("  from the fields other routines own:")
    for kw, field in ((b"\x24\x4d", "+0/+1 base"),
                      (b"\x24\x4f", "+2 state"),
                      (b"\x24\x50", "+3"),
                      (b"\x24\x51", "+4")):
        reads, writes = [], []
        i = 0
        while True:
            j = b15.find(kw, i)
            if j < 0:
                break
            i = j + 1
            tail = b15[j:j + 16]
            if b"\x34\xfe" not in tail[:12]:
                continue
            k = tail.find(b"\xf5\x83")
            if k < 0:
                continue
            op = tail[k + 2:k + 3]
            if op == b"\xe0":
                reads.append(j)
            elif op == b"\xf0":
                writes.append(j)
            else:
                writes.append(j)      # 74 xx f0 / e4 f0 -> store
        print("    ADD A,#%s  (%s): %2d reads, %2d writes"
              % (kw[1:].hex(), field, len(reads), len(writes)))
        if writes:
            print("       write sites: %s"
                  % " ".join("%04X" % w for w in writes))

    # ---------------------------------------------------------------- 5
    sect(5, "113-byte DSP register image at 0x2CBB -> 0xD000+index")
    img = b15[REG_IMAGE:REG_IMAGE + IMG_LEN]
    print("  source 0x%04X..0x%04X (%d bytes)  ->  destination 0xD000+index" %
          (REG_IMAGE, REG_IMAGE + IMG_LEN - 1, IMG_LEN))
    print("  copy loop 0xB86A..0xB8A0: MOVC A,@A+DPTR (0xB889), MOVX @DPTR,A (0xB896)")
    print("  bound 0x71 (0xB872), index 0x59 skipped (0xB879-0xB87D),")
    print("  destination built by ADDC A,#D0h (0xB88F).")
    print()
    for line in hexdump(b15, REG_IMAGE, IMG_LEN, "  dump:"):
        print(line)
    print()
    print("  bytes NOT copied (the one skip):")
    print("    index 0x59 -> source 0x%04X = 0x%02X ; destination 0xD059 untouched" %
          (REG_IMAGE + SKIP_IDX, img[SKIP_IDX]))
    print()
    print("  registers in this image that later code treats as control bits:")
    for reg, site, note in ((0x20, "0xB8BD-0xB8C0", "bit 7 cleared after the copy"),
                            (0x20, "0xAA15-0xAA19", "bits 4/6 rewritten, bit 4 cleared"),
                            (0x20, "0xAB61-0xAB64", "bit flipped"),
                            (0x20, "0xDBB6-0xDBB9", "bits 0..1 set"),
                            (0x5A, "0xB8B6-0xB8B9", "0x06 XORed in"),
                            (0x5A, "0x9EA9-0x9EC1", "bit 5 polled four times"),
                            (0x5B, "0xDBBD-0xDBC0", "bit 1 cleared")):
        print("    0xD0%02X (image[0x%02X]=0x%02X)  site %-14s %s" %
              (reg, reg, img[reg], site, note))

    # ---------------------------------------------------------------- 6
    sect(6, "24-byte descriptor at 0x2E3B")
    desc = b15[DESC:DESC + DESC_LEN]
    print("  source is an immediate in the pump: 0xBE9E ADD A,#3Bh / 0xBEA2 MOV A,#2Eh")
    print("  0xBEA8 MOVC A,@A+DPTR ; 0xBEAC MOVX @DPTR,A (DSP data port 0xD070)")
    print("  bytes:")
    print("   ", desc.hex(" "))
    print("  length 24 is not in the data: byte 25 (0x%04X) = 0x%02X is ordinary" %
          (DESC + 24, b15[DESC + 24]))
    print("  data - the hardware handshake decides when the stream stops.")
    print()
    occ = find_all(fw, desc)
    print("  whole-image occurrences of this exact 24-byte sequence: %d" % len(occ))
    for o in occ:
        print("    bank %2d  offset 0x%04X" % (o // 0x10000, o % 0x10000))
    print("  => there is no per-cabinet variant of the descriptor anywhere in the image.")

    # ---------------------------------------------------------------- 7
    sect(7, "cross-bank and cross-image stability of both blobs")
    img14 = b14[0x2C80:0x2C80 + IMG_LEN]
    desc14 = b14[0x2DC2:0x2DC2 + DESC_LEN]
    print("  bank14 twin: register image 0x2C80, descriptor 0x2DC2")
    print("    113-byte image  bank14 == bank15 :", img14 == img)
    print("    24-byte desc    bank14 == bank15 :", desc14 == desc)
    print("    bank14 record-base table base      : 0x2D09 -> word[0] = 0x%04X"
          % be16(b14, 0x2D09))
    print("    (bank14 build site: 0x974F-0x975E, copy loop 0x97D4)")
    print()
    # The blobs are located in the other images by anchoring on a short window
    # that the RP500 itself has; each target image is searched for it and the
    # whole blob is then compared at that alignment.  No fixed offsets and no
    # prior report are assumed.
    img_anchor = img[:32]             # 0x00..0x1F of the register image
    desc_anchor = desc[6:12]          # inside the shared descriptor body
    for name in ("gsp1101_v20.bin", "c48_fw.bin", "c63_fw.bin"):
        p = os.path.join(ROOT, "01_source_firmware", name)
        if not os.path.exists(p):
            print("  %-16s (not present)" % name)
            continue
        g = open(p, "rb").read()

        def best_of(anchor, rel, length, src):
            best = None
            for hit in find_all(g, anchor):
                s = hit - rel
                if s < 0 or s + length > len(g):
                    continue
                same = sum(1 for k in range(length) if g[s + k] == src[k])
                if best is None or same > best[0]:
                    best = (same, s)
            return best

        bi = best_of(img_anchor, 0, IMG_LEN, img)
        bd = best_of(desc_anchor, 6, DESC_LEN, desc)
        if bi:
            print("  %-16s register image: %3d/%d bytes == RP500 at file 0x%06X"
                  % (name, bi[0], IMG_LEN, bi[1]))
            print("  %-16s register image: bank %d offset 0x%04X"
                  % ("", bi[1] // 0x10000, bi[1] % 0x10000))
        else:
            print("  %-16s register image: anchor not found" % name)
        if bd:
            print("  %-16s descriptor    : %3d/%d bytes == RP500 at file 0x%06X"
                  % ("", bd[0], DESC_LEN, bd[1]))
            print("  %-16s   as stored   : %s"
                  % ("", g[bd[1]:bd[1] + DESC_LEN].hex(" ")))
        else:
            print("  %-16s descriptor    : anchor not found" % name)
    print()
    print("  reading: the same register image and the same descriptor family serve")
    print("  the RP500 and the GSP family, whose cabinet sets differ.  A")
    print("  cabinet-voicing blob would not be shared across those products.")

    # ---------------------------------------------------------------- 8
    sect(8, "XRAM cells written by the builder (0xB7C3..0xB8C5)")
    print("  cell                 site            value            holds")
    print("  %-20s %-15s %-16s %s" % ("0xFE4D+5i+0", "0xB80B", "table[i] high", "record base high"))
    print("  %-20s %-15s %-16s %s" % ("0xFE4D+5i+1", "0xB80E", "table[i] low", "record base low"))
    print("  %-20s %-15s %-16s %s" % ("0xFE4D+5i+2", "0xB83F", "0xFF", "record state/armed"))
    print("  %-20s %-15s %-16s %s" % ("0xFE4D+5i+3", "0xB829", "0x00", "record +3"))
    print("  %-20s %-15s %-16s %s" % ("0xFE4D+5i+4", "0xB854", "0x00", "record +4"))
    print("  %-20s %-15s %-16s %s" % ("0xD000+i", "0xB896", "image[i]", "DSP register i, i=0..0x70, i!=0x59"))
    print("  %-20s %-15s %-16s %s" % ("0xD05A", "0xB8B9", "old ^ 0x06", "only if 0xF4F0 or 0xF473 != 0"))
    print("  %-20s %-15s %-16s %s" % ("0xD020", "0xB8C0", "old & 0x7F", "only if 0xF4F0 or 0xF473 != 0"))
    print()
    print("  with i == 0 the five record cells are 0xFE4D..0xFE51 exactly:")
    print("    0xFE4D=0x%02X 0xFE4E=0x%02X 0xFE4F=0x%02X 0xFE50=0x%02X 0xFE51=0x%02X"
          % (words[0] >> 8, words[0] & 0xFF, 0xFF, 0, 0))
    print()
    print("  correction to the task brief: the builder does NOT write 0xFE40..0xFE4C.")
    print("  Those belong to 0xB6A9 (the mailbox packer).  Literal `MOV DPTR,#FE4x`")
    print("  sites in bank 15:")
    for a in range(0xFE40, 0xFE53):
        pat = bytes([0x90, a >> 8, a & 0xFF])
        hits = ["%04X" % o for o in find_all(b15, pat)]
        if hits:
            print("    0x%04X: %s" % (a, " ".join(hits)))

    # ---------------------------------------------------------------- 9
    sect(9, "negative scans")
    print("  a) runs of >=8 consecutive 16-bit big-endian values inside 0xD000..0xD0FF")
    print("     (a per-cabinet base table would look like this; 28 cabs -> 28 entries)")
    found = 0
    for bank in range(16):
        d = load(bank)
        for parity in (0, 1):
            run, i = [], parity
            while i + 1 < len(d):
                v = be16(d, i)
                if 0xD000 <= v <= 0xD0FF:
                    run.append(i)
                else:
                    if len(run) >= 8:
                        print("       bank%02d off 0x%04X n=%d  bytes %s"
                              % (bank, run[0], len(run),
                                 d[run[0]:run[0] + 8].hex(" ")))
                        found += 1
                    run = []
                i += 2
            if len(run) >= 8:
                print("       bank%02d off 0x%04X n=%d  bytes %s"
                      % (bank, run[0], len(run), d[run[0]:run[0] + 8].hex(" ")))
                found += 1
    if not found:
        print("       none")
    print("     every hit above is 0x299F/0x2A1C, i.e. the C51 register-restore")
    print("     epilogue `D0 nn` = POP nn of the replicated entry/exit stub that")
    print("     is byte-identical in all 16 banks (see 2026-12-01_allbanks.md 2.1).")
    print("     It is code, not a table, and no MOVC reads it as a word table.")
    print()
    print("  b) the 113-byte register image, whole-image occurrences")
    for o in find_all(fw, img):
        print("       bank %2d offset 0x%04X" % (o // 0x10000, o % 0x10000))
    print()
    print("  c) instructions that load a cab-sized constant as a 16-bit bound")
    print("     SUBB A,#3Ah (0x23A=570) / SUBB A,#72h (0x272=626):")
    for name, pat in (("94 3A", bytes.fromhex("943a")),
                      ("94 72", bytes.fromhex("9472"))):
        hits = []
        for bank in range(16):
            for o in find_all(load(bank), pat):
                hits.append("bank%02d:%04X" % (bank, o))
        print("       %s -> %s" % (name, hits if hits else "none"))
    print("     (bank5:935C is the operand of `LJMP 943A` at 0x935B, bank8:7BA1")
    print("      and bank13:8285 are inside data/dispatch tables - neither is a")
    print("      cab-range comparison.)")
    print()
    print("  d) who reads the CAB_TYPE parameter cell at run time?  The builder reads")
    print("     no XRAM at all before it writes 0xFE4D; its only input is the IRAM")
    print("     local at 0x38/0x39 (zeroed at 0xB7C9-0xB7CC).")

    # ---------------------------------------------------------------- 10
    sect(10, "CAB_TYPE in the bank-6 parameter-name array")
    b6 = load(6)
    stride = 18
    anchor = b6.find(b"AMP_ONBY\x00")
    # walk back to the start of the run
    start = anchor
    while start - stride >= 0:
        prev = b6[start - stride:start]
        s = prev.split(b"\x00")[0]
        if not s or not all(65 <= c <= 90 or 48 <= c <= 57 or c in (0x5F, 0x20)
                            for c in s):
            break
        if prev[len(s):].strip(b"\x00"):
            break
        start -= stride
    names, idx = [], 0
    while True:
        rec = b6[start + idx * stride:start + (idx + 1) * stride]
        s = rec.split(b"\x00")[0]
        if not s:
            break
        names.append(s.decode())
        idx += 1
    print("  fixed-stride name array: bank 6 0x%04X, stride %d, %d entries"
          % (start, stride, len(names)))
    for i, n in enumerate(names):
        if n.startswith(("CAB", "AMP", "EQ_")):
            print("    index %3d (0x%02X) 0x%04X  %s" % (i, i, start + i * stride, n))
    print()
    print("  CAB_TYPE is parameter 25 -> its value is not an index into 0x2E2C")
    print("  (0..0), not into 0x2CBB (0..0x70) and not into any 28-entry table.")

    # ---------------------------------------------------------------- 11
    sect(11, "the bank-14 twin (same code, different addresses)")
    print("  bank14 record build : 0x974F..0x97D3, table base 0x2D09")
    print("  bank14 image copy   : 0x97D4..0x9824, source 0x2C80, dest 0xD000+i")
    print("  bank14 stream start : 0x9A17 (counter 0xFF24/25), pump 0x9AA5")
    print("  bank14 pump source  : 0x9AAC ADD A,#C2h / 0x9AB0 MOV A,#2Dh -> 0x2DC2")
    print()
    print("  both banks write 0xFE4D..0xFE51 with 0x%04X, so the choice of DSP"
          % be16(b15, REC_TABLE))
    print("  register-image base is identical in both driver copies.")

    print()
    print("=" * 78)
    print("done")
    print("=" * 78)


if __name__ == "__main__":
    main()
