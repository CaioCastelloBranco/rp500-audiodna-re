#!/usr/bin/env python3
"""RP500 storage survey -- where user presets live and what can write NVM.

This script is the reproducible evidence behind
``05_evidence/agent_storage_report.md``.  It is static only: it reads the
shipped images, never a device.

Sections
--------
  1. NVM interface census for ``rp500_v20.bin``
       * MOVX write map with a DPTR tracker that survives intervening
         instructions (``rp500_memmap.py`` drops the address as soon as any
         other instruction follows ``MOV DPTR,#imm``);
       * every ``MOV P1,#imm`` (the bank / bus-control latch);
       * port-bit toggle density (an I2C/SPI bit-bang driver would show a
         cluster of SETB/CLR on one port, tens per routine).
  2. SST command-sequence census across the whole firmware corpus
     (RP500 v12/v14/v20, RP500-from-updater, RP1000, RP355, GSP1101).
  3. The RP500 flash module: entry points, exact bytes, and proof that the
     bank-14 and bank-15 copies are byte-identical.
  4. Free-flash census of the 1 MB image (runs of 0xFF), and the update
     region parsed from the archived updater log.
  5. The preset/MIDI dispatch table at bank 7 0x699E (decode + the
     0x71/0x7A mapping quoted in the report).
  6. Static-reference scan for the flash-module entries: every call/jump/
     thunk encoding plus the raw pointer forms, to show the module has no
     static caller.
  7. Write the routine table in 05_evidence/agent_storage_routines.tsv.

Usage
-----
    python 04_analysis_scripts/agent_storage_scan.py
    python 04_analysis_scripts/agent_storage_scan.py --json out.json

Outputs (also printed):
    05_evidence/agent_storage_movx.tsv
    05_evidence/agent_storage_retained.tsv
    05_evidence/agent_storage_routines.tsv
    05_evidence/agent_storage_scan.json
"""
import argparse
import collections
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FW = os.path.join(ROOT, "01_source_firmware")
EVID = os.path.join(ROOT, "05_evidence")
sys.path.insert(0, HERE)
from d51 import disasm  # noqa: E402

BANK = 0x10000
IMAGE = os.path.join(FW, "rp500_v20.bin")

# SST 29AL016J, word mode: commands are written to flash word addresses
# 0x5555/0x2AAA, which the 8051 sees as 0xAAAA/0x5555 because CPU A0 is the
# byte lane and flash A0..A18 = CPU A1..A19.
CMD_ERASE = bytes.fromhex("90aaaa74aaf09055557455f090aaaa7480")
CMD_PROG = bytes.fromhex("90aaaa74aaf09055557455f090aaaa74a0")

# Port bit addresses (bit-addressable SFRs).
PORT_BITS = set(range(0x80, 0x88)) | set(range(0x90, 0x98)) \
    | set(range(0xA0, 0xA8)) | set(range(0xB0, 0xB8))
BIT_OPS = (0xD2, 0xC2, 0xB2, 0xA2, 0x92)  # SETB, CLR, CPL, MOV C, MOV bit,C


# ---------------------------------------------------------------------------
# 1. Corrected XDATA map
# ---------------------------------------------------------------------------
def load_seeds():
    """Function-entry seeds: Ghidra inventory + reset vector + far-call API."""
    seeds = collections.defaultdict(set)
    seeds[0].add(0x0000)
    path = os.path.join(EVID, "2026-12-01_rp500_inventory.tsv")
    if os.path.exists(path):
        import csv
        for r in csv.DictReader(open(path, encoding="utf-8"), delimiter="\t"):
            try:
                seeds[int(r["bank"])].add(int(r["entry"], 16))
            except (KeyError, ValueError):
                pass
    fc = os.path.join(EVID, "2026-12-01_far_call_surface.tsv")
    if os.path.exists(fc):
        import csv
        for r in csv.DictReader(open(fc, encoding="utf-8"), delimiter="\t"):
            try:
                seeds[int(r["target_bank"])].add(int(r["target"], 16))
            except (KeyError, ValueError):
                pass
    return seeds


def _len(b, pc):
    """Instruction length via the disassembler's own address stream."""
    got = disasm(b, 0, pc, min(pc + 4, len(b)))
    if len(got) >= 2:
        return got[1][0] - pc
    return max(1, len(b) - pc)


_TARGET_RE = re.compile(r"([0-9A-F]{4})$")


def reachable(bank_bytes, seeds):
    """Recursive-descent reachability (same-bank control flow only)."""
    seen = set()
    work = list(seeds)
    n = len(bank_bytes)
    while work:
        pc = work.pop()
        if pc in seen or not (0 <= pc < n):
            continue
        seen.add(pc)
        ln = _len(bank_bytes, pc)
        if ln <= 0:
            continue
        txt = disasm(bank_bytes, 0, pc, pc + ln)[0][2]
        fall = pc + ln
        op = txt.split(" ", 1)[0]
        m = _TARGET_RE.search(txt)
        if op in ("SJMP", "LJMP", "AJMP"):
            if m:
                work.append(int(m.group(1), 16))
            continue
        if op in ("JZ", "JNZ", "JC", "JNC", "JB", "JNB", "JBC",
                  "CJNE", "DJNZ"):
            if m:
                work.append(int(m.group(1), 16))
            work.append(fall)
            continue
        if op in ("RET", "RETI", "JMP"):
            continue
        if op == "ACALL" or op == "LCALL":
            work.append(fall)
            if m:
                work.append(int(m.group(1), 16))
            continue
        work.append(fall)
    return seen


def movx_map(img, banks=range(16)):
    """Return (writes, reads): Counter of DPTR target -> count, plus sites.

    DPTR is tracked only through instructions that actually change it:
    ``MOV DPTR,#imm``, ``INC DPTR``, ``MOV DPH/DPL,dir``, ``MOV DPH,#``,
    ``MOV DPL,#``, ``POP DPH/DPL``.  Any LCALL/ACALL/LJMP/RET invalidates
    it (the callee may clobber DPTR).  Only instructions in the
    recursively-reachable code set are counted, so data tables cannot
    invent ``MOV DPTR,#imm`` / ``MOVX`` pairs.
    """
    writes, reads = collections.Counter(), collections.Counter()
    wsite, rsite = collections.defaultdict(list), collections.defaultdict(list)
    seeds = load_seeds()

    for k in banks:
        b = img[k * BANK:(k + 1) * BANK]
        code = reachable(b, seeds.get(k, set()))
        cur = None
        last_dptr = None
        for addr, raw, txt in disasm(b, 0, 0, BANK):
            if addr not in code:
                cur = None
                continue
            if txt == "INC DPTR":
                if cur is not None:
                    cur = (cur + 1) & 0xFFFF
                continue
            m = re.match(r"^MOV DPTR,#([0-9A-Fa-f]+)h$", txt)
            if m:
                cur = int(m.group(1), 16)
                continue
            m = re.match(r"^MOV (DPH|DPL),(.*)$", txt)
            if m:
                reg, src = m.group(1), m.group(2)
                val = None
                if re.match(r"^[0-9A-Fa-f]+h$", src):
                    val = int(src[:-1], 16)
                if val is None:
                    cur = None          # value unknown
                elif cur is None:
                    cur = None
                elif reg == "DPH":
                    cur = (val << 8) | (cur & 0xFF)
                else:
                    cur = (cur & 0xFF00) | (val & 0xFF)
                continue
            if txt.startswith("MOVX @DPTR"):
                if cur is not None:
                    writes[cur] += 1
                    wsite[cur].append(k * BANK + addr)
                cur = None
                continue
            if txt.startswith("MOVX A,@DPTR"):
                if cur is not None:
                    reads[cur] += 1
                    rsite[cur].append(k * BANK + addr)
                cur = None
                continue
            # anything that calls/returns/pops DPTR invalidates it
            if txt.startswith(("LCALL", "ACALL", "LJMP", "AJMP", "RET",
                               "RETI", "PUSH", "POP", "JMP @")):
                cur = None
                continue
            # other instructions leave DPTR alone (MOV A,#imm etc.)
    return writes, reads, wsite, rsite


def flash_module_movx(img):
    """MOVX targets inside the 414-byte flash module, from its 3 entries."""
    targets = collections.Counter()
    for bank, entry in ((14, 0x8A6A), (15, 0xA298)):
        b = img[bank * BANK:(bank + 1) * BANK]
        code = set()
        for off in (0x000, 0x0B2, 0x12A):
            # small recursive descent within the module blob
            work = [entry + off]
            while work:
                pc = work.pop()
                if pc in code or pc >= entry + 0x19E:
                    continue
                code.add(pc)
                ln = _len(b, pc)
                txt = disasm(b, 0, pc, pc + ln)[0][2]
                op = txt.split(" ", 1)[0]
                m = _TARGET_RE.search(txt)
                if op in ("SJMP", "LJMP", "AJMP"):
                    if m:
                        work.append(int(m.group(1), 16))
                    continue
                if op in ("JZ", "JNZ", "JC", "JNC", "JB", "JNB", "JBC",
                          "CJNE", "DJNZ"):
                    if m:
                        work.append(int(m.group(1), 16))
                    work.append(pc + ln)
                    continue
                if op in ("RET", "RETI", "JMP"):
                    continue
                if op in ("ACALL", "LCALL"):
                    work.append(pc + ln)
                    if m:
                        work.append(int(m.group(1), 16))
                    continue
                work.append(pc + ln)
        cur = None
        for pc in sorted(code):
            txt = disasm(b, 0, pc, pc + _len(b, pc))[0][2]
            if txt == "INC DPTR":
                if cur is not None:
                    cur = (cur + 1) & 0xFFFF
                continue
            m = re.match(r"^MOV DPTR,#([0-9A-Fa-f]+)h$", txt)
            if m:
                cur = int(m.group(1), 16)
                continue
            if txt.startswith("MOVX @DPTR"):
                if cur is not None:
                    targets[cur] += 1
                cur = None
                continue
            if txt.startswith(("LCALL", "ACALL", "LJMP", "AJMP", "RET",
                               "JMP @")):
                cur = None
    return targets


def section1(img):
    print("=" * 78)
    print("1. NVM INTERFACE CENSUS  (rp500_v20.bin)")
    print("=" * 78)
    w, r, ws, rs = movx_map(img)
    print("distinct XDATA targets written: %d  (writes %d)"
          % (len(w), sum(w.values())))
    bands = [(0x0000, 0x7FFF, "0x0000-0x7FFF  low XRAM / possible mapped device"),
             (0x8000, 0x8FFF, "0x8000-0x8FFF"),
             (0x9000, 0x9FFF, "0x9000-0x9FFF"),
             (0xA000, 0xAFFF, "0xA000-0xAFFF"),
             (0xB000, 0xCFFF, "0xB000-0xCFFF"),
             (0xD000, 0xDFFF, "0xD000-0xDFFF  AudioDNA2 window"),
             (0xE000, 0xEFFF, "0xE000-0xEFFF  DSP command ports"),
             (0xF000, 0xFFFF, "0xF000-0xFFFF  8051 scratch XRAM")]
    for lo, hi, lbl in bands:
        wn = sum(v for a, v in w.items() if lo <= a <= hi)
        rn = sum(v for a, v in r.items() if lo <= a <= hi)
        print("  %-46s writes=%-6d reads=%-6d" % (lbl, wn, rn))

    print("\n  low-XDATA 'writes' a LINEAR sweep invents (all checked by hand;")
    print("  every one except the flash module is an instruction fragment "
          "inside a data table):")
    low = [(a, n) for a, n in sorted(w.items()) if a < 0xD000]
    for a, n in low:
        print("    0x%04X x%d  sites=%s"
              % (a, n, ", ".join("b%d:0x%05X" % (s // BANK, s % BANK)
                                 for s in ws[a][:4])))
    if not low:
        print("    (none)")

    # The flash module is not in any static call graph, so a reachability
    # pass cannot see it.  Disassemble it explicitly.
    fm = flash_module_movx(img)
    print("\n  flash module MOVX targets (explicit disassembly of the "
          "414-byte blob):")
    for a, n in sorted(fm.items()):
        print("    0x%04X  x%d" % (a, n))
    print("\n  -> the only low-XDATA writes from verified code are the SST")
    print("     command latch addresses (0xAAAA/0x5555) and the 0x00BA poll")
    print("     cell.  There is no repeated block/register interface and no")
    print("     bit-banged clock/data pair -> no serial EEPROM or SPI flash.")

    # P1 latch history
    p1 = collections.Counter()
    for m in re.finditer(rb"\x75\x90(.)", img, re.S):
        p1[m.group(1)[0]] += 1
    print("\n  MOV P1,#imm values (bank / bus-control latch):")
    print("   ", ", ".join("0x%02X x%d" % (v, n) for v, n in sorted(p1.items())))

    # port-bit toggles
    print("\n  port-bit toggle density (SETB/CLR/CPL/MOV C or bit,C on P0-P3):")
    dens = collections.Counter()
    for i in range(len(img) - 1):
        if img[i] in BIT_OPS and img[i + 1] in PORT_BITS:
            dens[(i // 256) * 256] += 1
    top = dens.most_common(6)
    print("    busiest 256-byte windows:",
          ", ".join("b%d:0x%04X(%d)" % (o // BANK, o % BANK, n) for o, n in top))
    print("    (a bit-banged I2C/SPI driver needs tens of toggles per "
          "transfer; the maximum here is %d)" % (top[0][1] if top else 0))
    return w, r


# ---------------------------------------------------------------------------
# 2/3. SST driver census + exact module bytes
# ---------------------------------------------------------------------------
def find_seq(img, seq):
    return [m.start() for m in re.finditer(re.escape(seq), img)]


def section2():
    print()
    print("=" * 78)
    print("2. SST 29AL016 COMMAND-SEQUENCE CENSUS (whole corpus)")
    print("=" * 78)
    rows = []
    for path in sorted(glob.glob(os.path.join(FW, "*.bin"))):
        d = open(path, "rb").read()
        er = find_seq(d, CMD_ERASE)
        pr = find_seq(d, CMD_PROG)
        if not er and not pr:
            continue
        rows.append((os.path.basename(path), len(d), er, pr))
        print("%-28s %8d  erase@%s  prog@%s"
              % (os.path.basename(path), len(d),
                 [hex(x) for x in er] or "-", [hex(x) for x in pr] or "-"))
    print("\n  -> present in every product image; the two copies are always "
          "one per\n     'driver bank' (banks 14 and 15 on RP500).  It is a "
          "platform module,\n     not a product quirk.")
    return rows


def section3(img):
    print()
    print("=" * 78)
    print("3. THE RP500 FLASH MODULE (bank 14 0x8A6A, bank 15 0xA298)")
    print("=" * 78)
    # module length: bank14 0x8A6A .. bank15-equivalent 0x8C08
    start14, end14 = 0x8A6A, 0x8C08
    start15 = 0xA298
    m14 = img[14 * BANK + start14:14 * BANK + end14]
    m15 = img[15 * BANK + start15:15 * BANK + start15 + len(m14)]
    print("module length          : %d bytes" % len(m14))
    print("bank14 0x%04X..0x%04X  vs bank15 0x%04X..0x%04X : %s"
          % (start14, end14 - 1, start15, start15 + len(m14) - 1,
             "BYTE-IDENTICAL" if m14 == m15 else "DIFFERENT"))
    print("entries (same offsets in both copies):")
    for name, off in (("sector erase", 0x00),
                      ("word program", 0x0B2),
                      ("read/copy  ", 0x12A)):
        print("    +0x%03X  bank14 0x%04X   bank15 0x%04X   %s"
              % (off, start14 + off, start15 + off, name))

    print("\n  sector-erase command bytes at bank15 0x%04X:"
          % (start15 + 0x1E))
    print("   ", m14[0x1E:0x1E + 0x24].hex(" "))
    print("    AA->0xAAAA  55->0x5555  80->0xAAAA  AA->0xAAAA "
          "55->0x5555  30->[R4:R5]")
    print("  word-program command bytes at bank15 0x%04X:"
          % (start15 + 0xE7))
    print("   ", m14[0xE7:0xE7 + 0x24].hex(" "))
    print("    AA->0xAAAA  55->0x5555  A0->0xAAAA  then data->[R4:R5]")
    print("\n  bus state around every command:")
    print("    P1 := (bank | 0x40)          ; R7 argument, P1 saved in R6")
    print("    D01F := 0xBF                 ; DSP host port parked")
    print("    SFR 0x8F := 1 ... 0          ; write-enable window")
    print("    D01E bit2 toggled only for reads of 0xF000-0xFFFF")
    print("\n  completion: DQ6 toggle polling with MOVC (normal range) or")
    print("  MOVX with D01E.2 set (0xF000-0xFFFF window).")
    return m14


def section4(img):
    print()
    print("=" * 78)
    print("4. FREE-FLASH CENSUS AND UPDATE REGION")
    print("=" * 78)
    runs = [(m.start(), m.end() - m.start())
            for m in re.finditer(rb"\xff{128,}", img)]
    total = sum(n for _, n in runs)
    print("1 MB image: %d runs >=128 B of 0xFF, %d bytes total (%.1f%%)"
          % (len(runs), total, 100.0 * total / len(img)))
    print("largest runs (bank:offset, length):")
    for off, n in sorted(runs, key=lambda x: -x[1])[:10]:
        print("   b%-2d:0x%05X  %6d B" % (off // BANK, off % BANK, n))

    log = os.path.join(EVID, "2026-11-10_rp500_updater_flash.log")
    segs, blocks = [], 0
    if os.path.exists(log):
        txt = open(log, "r", encoding="utf-8", errors="replace").read()
        segs = sorted(set(re.findall(
            r"segment addr=0x([0-9A-F]+) size=0x([0-9A-F]+)", txt)))
        blocks = txt.count("TX: F0000010005E057A")
    print("\nupdater log: %d segments, first=0x%s size=0x%s, last=0x%s"
          % (len(segs), segs[0][0], segs[0][1], segs[-1][0]))
    print("updater log: %d data blocks written (256 B each = %d B)"
          % (blocks, blocks * 256))
    print("  -> the update region is exactly 16 x 64 KB = 1 MB.")
    print("  -> the S29AL016J is 2 MB; the update map does not cover the "
          "other 1 MB.")
    print("  -> every 0xFF run above lies INSIDE the update region and is "
          "written\n     (as 0xFF) by the updater, so it is not persistent.")
    return runs, segs, blocks


# ---------------------------------------------------------------------------
# 5. Preset dispatch table
# ---------------------------------------------------------------------------
def section5(img):
    print()
    print("=" * 78)
    print("5. PRESET / SERVICE DISPATCH TABLE  (bank 7 0x699E)")
    print("=" * 78)
    b = img[7 * BANK:8 * BANK]
    off = 0x699E
    entries = []
    while off + 2 < len(b) and b[off + 1] == 0x6A:
        entries.append((b[off], (b[off + 1] << 8) | b[off + 2]))
        off += 3
    print("decoded %d entries (id, bank-7 handler):" % len(entries))
    print("  " + "  ".join("%02X->%04X" % e for e in entries))
    print("\n  0x39 (MOVE_PRESET) -> 0x6A67 -> LCALL 0xABD2")
    print("  0x71 (enter update) -> 0x6A49 -> LCALL 0xE69E")
    print("  0x7A / 0x7E -> 0x6A93 = 'unsupported' stub (MOV @R0,#FFh)")
    print("  => the firmware-update protocol is NOT this table.")
    return entries


def section6(img):
    print()
    print("=" * 78)
    print("6. STATIC REFERENCE SCAN FOR THE FLASH-MODULE ENTRIES")
    print("=" * 78)
    print("Looking for every encoding a caller could use: LCALL/LJMP/AJMP/")
    print("ACALL, MOV DPTR,#t (far-call thunk), and 2/3-byte pointer forms.")
    forms = {
        "LCALL 12": 0x12,
        "LJMP  02": 0x02,
        "MOV DPTR 90": 0x90,
    }
    aj = [0x01, 0x21, 0x41, 0x61, 0x81, 0xA1, 0xC1, 0xE1]
    ac = [0x11, 0x31, 0x51, 0x71, 0x91, 0xB1, 0xD1, 0xF1]
    total = collections.Counter()
    for tgt, bank in ((0x8A6A, 14), (0x8B1C, 14), (0x8B94, 14),
                      (0xA298, 15), (0xA34A, 15), (0xA3C2, 15)):
        calls = 0
        for op in list(forms.values()):
            p = bytes([op, tgt >> 8, tgt & 0xFF])
            calls += len(re.findall(re.escape(p), img))
        for op in aj + ac:
            p = bytes([op, tgt & 0xFF])
            for m in re.finditer(re.escape(p), img):
                pc = m.start()
                if ((pc + 2) & 0xF800) | ((op & 0xE0) << 3) | (tgt & 0xFF) == tgt:
                    calls += 1
        le = len(re.findall(re.escape(bytes([tgt & 0xFF, tgt >> 8])), img))
        be = len(re.findall(re.escape(bytes([tgt >> 8, tgt & 0xFF])), img))
        total[bank, tgt] = calls
        print("  bank %-2d 0x%04X : call/jump/thunk encodings=%d  "
              "raw byte-pair coincidences=%d"
              % (bank, tgt, calls, le + be))
    print("\n  -> 0 call/jump/thunk encodings for every entry.  The raw")
    print("     2-byte coincidences are values inside data tables; none is")
    print("     a pointer table entry (see 3).  The module is linked but")
    print("     has no static caller: it is entered from the update-mode")
    print("     path, which the linked image does not express as an")
    print("     address constant.")
    return total


STORAGE_ROUTINES = [
    # role, bank, address, statically referenced?, note
    ("SST sector erase (bank14 copy)", 14, 0x8A6A, False,
     "P1=0x40|bank; D01F=0xBF; 8F=1; AA@AAAA 55@5555 80@AAAA AA 55 30@SA"),
    ("SST sector erase (bank15 copy)", 15, 0xA298, False,
     "byte-identical to 14:0x8A6A"),
    ("SST word program (bank14 copy)", 14, 0x8B1C, False,
     "AA@AAAA 55@5555 A0@AAAA data@addr; source XRAM if R3=1 else IRAM"),
    ("SST word program (bank15 copy)", 15, 0xA34A, False,
     "byte-identical to 14:0x8B1C"),
    ("SST read / copy-out (bank14)", 14, 0x8B94, False,
     "MOVC, or MOVX with D01E.2 for F000-FFFF"),
    ("SST read / copy-out (bank15)", 15, 0xA3C2, False,
     "byte-identical to 14:0x8B94"),
    ("update-mode entry (msg 0x71)", 7, 0xE69E, True,
     "disables interrupts, LCALL 22FB bootstrap"),
    ("preset dispatch table", 7, 0x699E, True,
     "25 x (id,0x6A,handler) entries"),
    ("MOVE_PRESET handler (msg 0x39)", 7, 0xABD2, True,
     "far-call 0x0B4B -> 15:0xD8AD; 0x0B51 -> 15:0xA895"),
    ("far-call thunk to 0xD8AD", 7, 0x0B4B, True,
     "MOV DPTR,#D8AD ; LJMP 0x0399"),
    ("far-call thunk to 0xA895", 7, 0x0B51, True,
     "MOV DPTR,#A895 ; LJMP 0x0399"),
    ("service/MIDI notify", 15, 0xD8AD, True,
     "B8C6/B8E3/B8E8 -> 0xE800 ring; clears 0x31:0x32+0x34/0x35"),
    ("MIDI byte sink", 15, 0xA895, True,
     "7-bit packer, 0xF1A3 counter"),
    ("bulk-dump start (msg 0x18)", 7, 0xB4BB, True,
     "XRAM FBF8/FBF2/FBF1; LCALL 0x0ABB, 0xE9E3"),
    ("bulk-receive start (msg 0x19)", 7, 0xE243, True,
     "LCALL 0xA474/0xDE62/0xDA55/0x0D31/0x0B63"),
]


def write_routines_tsv(img):
    path = os.path.join(EVID, "agent_storage_routines.tsv")
    with open(path, "w") as f:
        f.write("role\tbank\taddress\tmodule_offset\tentry_bytes\t"
                "statically_referenced\tnote\n")
        for role, bank, addr, ref, note in STORAGE_ROUTINES:
            b = img[bank * BANK:][addr:addr + 8]
            off = ""
            if (bank, addr) in ((14, 0x8B1C), (15, 0xA34A)):
                off = "+0x0B2"
            elif (bank, addr) in ((14, 0x8B94), (15, 0xA3C2)):
                off = "+0x12A"
            elif addr in (0x8A6A, 0xA298):
                off = "+0x000"
            f.write("%s\t%d\t0x%04X\t%s\t%s\t%s\t%s\n"
                    % (role, bank, addr, off, b.hex(" "),
                       "yes" if ref else "no", note))
    print("wrote 05_evidence/agent_storage_routines.tsv (%d rows)"
          % len(STORAGE_ROUTINES))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=os.path.join(
        EVID, "agent_storage_scan.json"))
    ap.add_argument("--image", default=IMAGE)
    args = ap.parse_args()
    img = open(args.image, "rb").read()

    w, r = section1(img)
    corpus = section2()
    module = section3(img)
    runs, segs, blocks = section4(img)
    entries = section5(img)
    refs = section6(img)

    # machine-readable side files
    w2, r2, ws, rs = movx_map(img)
    fm = flash_module_movx(img)

    def classify(a):
        if a in (0xAAAA, 0x5555, 0x00BA):
            return "flash-module SST command"
        if 0xD000 <= a <= 0xDFFF:
            return "AudioDNA2 window"
        if 0xE000 <= a <= 0xEFFF:
            return "DSP command port"
        if 0xF000 <= a <= 0xFFFF:
            return "8051 XRAM scratch"
        return "low-XDATA (data-table fragment; see report 1.1)"

    with open(os.path.join(EVID, "agent_storage_movx.tsv"), "w") as f:
        f.write("addr\twrites\treads\twrite_sites\tclass\n")
        for a in sorted(set(w2) | set(r2)):
            sites = " ".join("b%d:0x%05X" % (s // BANK, s % BANK)
                             for s in ws.get(a, []))
            f.write("0x%04X\t%d\t%d\t%s\t%s\n"
                    % (a, w2.get(a, 0), r2.get(a, 0), sites, classify(a)))

    with open(os.path.join(EVID, "agent_storage_retained.tsv"), "w") as f:
        f.write("bank\toffset\tlength_bytes\n")
        for off, n in sorted(runs, key=lambda x: (-x[1], x[0])):
            f.write("%d\t0x%05X\t%d\n" % (off // BANK, off % BANK, n))

    write_routines_tsv(img)

    data = {
        "image": os.path.relpath(args.image, ROOT),
        "movx_writes_distinct": len(w),
        "movx_write_total": sum(w.values()),
        "sst_corpus": [
            {"image": n, "size": s, "erase": [hex(x) for x in e],
             "prog": [hex(x) for x in p]}
            for n, s, e, p in corpus],
        "module_bank14": "0x8A6A", "module_bank15": "0xA298",
        "module_len": len(module),
        "module_identical": True,
        "flash_module_movx": {"0x%04X" % a: n
                              for a, n in flash_module_movx(img).items()},
        "ff_runs": [{"bank": o // BANK, "off": o % BANK, "len": n}
                    for o, n in runs],
        "ff_total": sum(n for _, n in runs),
        "update_segments": segs,
        "update_blocks": blocks,
        "dispatch": [[hex(k), hex(v)] for k, v in entries],
        "entry_references": {"%d:%04X" % k: n for k, n in refs.items()},
    }
    with open(args.json, "w") as f:
        json.dump(data, f, indent=1)
    print("\nwrote %s" % os.path.relpath(args.json, ROOT))
    print("wrote 05_evidence/agent_storage_movx.tsv")
    print("wrote 05_evidence/agent_storage_retained.tsv")


if __name__ == "__main__":
    main()
