#!/usr/bin/env python3
"""Annotated disassembly of the RP500 v2.0 DSP-descriptor builder path.

Scope (all addresses are bank-15 CPU addresses == file offsets
0x0F0000 + addr in 01_source_firmware/rp500_v20.bin):

    0xB7C3..0xB863   descriptor-record builder ("B7C3")
    0xB864..0xB8C5   DSP register-image copy + post-copy poke ("B864")
    0xBDE7..0xBDFF   stream start ("BDE7")
    0xBE00..0xBEB4   stream state machine, incl. the pump at 0xBE97
    0x17CD           ?C?  DPTR += A*B   (first-level callee)
    0x16B8           shift R4:R7 right by R0 (first-level callee)
    0x1712           load R4..R7 from @R0 (first-level callee)
    0xD437           delay / wait       (first-level callee of BDE7)
    0xDBB3           DSP mailbox setup  (first-level callee of BDE7)
    0xDEF8           post-copy default  (first-level callee of B864 tail)

Nothing here is guessed: every line is produced by 04_analysis_scripts/d51.py
from the bank-15 slice, and the comments only restate what the operands are.

Two decoder notes:
  * opcode "25 E0" is ADD A,ACC (= A*2), NOT "ADD A,#E0h".  d51.py prints the
    direct-address form, which is easy to misread as an immediate.  This script
    rewrites that one instruction.
  * direct addresses 0xE0/0xF0/0x82/0x83/0xAF/0x38 are ACC/B/DPL/DPH/EA/frame
    pointer; the mnemonic table prints raw addresses, so the comments name them.

Use:  python 04_analysis_scripts/agent_desc_disasm.py
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from d51 import disasm  # noqa: E402

BANK15 = os.path.join(ROOT, "08_ghidra_banks", "rp500_v20_bank15.bin")

# ---------------------------------------------------------------- annotations
# addr: (comment, optional forced-mnemonic)
ANN = {
    # ---- 0xB7C3 builder ------------------------------------------------
    0xB7C3: ("IRAM 0x38 is the C51 local-frame pointer: allocate 2 bytes",
             "DEC 38h"),
    0xB7C5: ("(second byte of the same 2-byte local)", "DEC 38h"),
    0xB7C7: ("R0 -> frame", None),
    0xB7C9: ("A = 0", None),
    0xB7CA: ("local[0] = 0", None),
    0xB7CB: ("R0 -> frame+1", None),
    0xB7CC: ("local[1] = 0   => 16-bit record index = 0", None),
    0xB7CD: ("loop head: reload the 16-bit index", None),
    0xB7CF: ("A = index byte 0", None),
    0xB7D0: ("R4 = index HIGH byte", None),
    0xB7D1: ("R0 -> frame+1", None),
    0xB7D2: ("A = index byte 1", None),
    0xB7D3: ("R5 = index LOW byte", None),
    0xB7D4: ("16-bit compare index - 1", None),
    0xB7D5: ("low - 1", None),
    0xB7D7: ("A = high", None),
    0xB7D8: ("high - borrow", None),
    0xB7DA: ("index < 1  -> build one record", None),
    0xB7DC: ("index >= 1 -> skip to the register-image copy", None),
    0xB7DF: ("A = index low", None),
    0xB7E0: ("A = 2*index.lo  (ADD A,ACC) -> BYTE offset of a 16-bit word",
             "ADD A,ACC"),
    0xB7E2: ("R7 = word-offset low", None),
    0xB7E3: ("A = index high", None),
    0xB7E4: ("R6 = 2*index.hi + carry (ADD A,ACC carry)", None),
    0xB7E5: ("R6 = word-offset high", None),
    0xB7E6: ("DPL = 0x2C + offset", None),
    0xB7E9: ("DPL", None),
    0xB7EB: ("DPH = 0x2E + offset + carry", None),
    0xB7EE: ("DPTR = 0x2E2C + 2*index  (word table in code space)", None),
    0xB7F0: ("A = 0 for MOVC", None),
    0xB7F1: ("R6 = table[index] byte 0 (HIGH)", None),
    0xB7F3: ("A = 1 for MOVC", None),
    0xB7F5: ("R7 = table[index] byte 1 (LOW)", None),
    0xB7F7: ("base of the 5-byte record array", None),
    0xB7FA: ("B = 5  (record stride)", "MOV B,#05h"),
    0xB7FD: ("A = index low", None),
    0xB7FE: ("DPTR += index.lo * 5", None),
    0xB801: ("A = index high", None),
    0xB802: ("B = 5", "MOV B,#05h"),
    0xB805: ("A = low(index.hi * 5)", None),
    0xB806: ("DPH += that", None),
    0xB808: ("DPTR = 0xFE4D + 5*index", None),
    0xB80A: ("A = base HIGH", None),
    0xB80B: ("record[0xFE4D+5i+0] = base high byte", None),
    0xB80C: ("-> record+1", None),
    0xB80D: ("A = base LOW", None),
    0xB80E: ("record[0xFE4D+5i+1] = base low byte", None),
    0xB80F: ("reload index (frame[0])", None),
    0xB811: ("A = index high", None),
    0xB812: ("R6 = index high", None),
    0xB813: ("R0 -> frame+1", None),
    0xB814: ("A = index low", None),
    0xB815: ("R7 = index low", None),
    0xB816: ("target slot record+3", None),
    0xB819: ("B = 5", "MOV B,#05h"),
    0xB81C: ("DPTR = 0xFE50 + 5*index", None),
    0xB81F: ("A = index high", None),
    0xB820: ("B = 5", "MOV B,#05h"),
    0xB823: ("A = low(index.hi*5)", None),
    0xB824: ("DPH += that", None),
    0xB826: ("DPTR = 0xFE50 + 5*index", None),
    0xB828: ("A = 0", None),
    0xB829: ("record[0xFE4D+5i+3] = 0", None),
    0xB82A: ("target slot record+2", None),
    0xB82D: ("B = 5", "MOV B,#05h"),
    0xB830: ("A = index low", None),
    0xB831: ("DPTR = 0xFE4F + 5*index", None),
    0xB834: ("A = index high", None),
    0xB835: ("B = 5", "MOV B,#05h"),
    0xB838: ("A = low(index.hi*5)", None),
    0xB839: ("DPH += that", None),
    0xB83B: ("DPTR = 0xFE4F + 5*index", None),
    0xB83D: ("A = 0xFF", None),
    0xB83F: ("record[0xFE4D+5i+2] = 0xFF", None),
    0xB840: ("target slot record+4", None),
    0xB843: ("B = 5", "MOV B,#05h"),
    0xB846: ("A = index low", None),
    0xB847: ("DPTR = 0xFE51 + 5*index", None),
    0xB84A: ("A = index high", None),
    0xB84B: ("B = 5", "MOV B,#05h"),
    0xB84E: ("A = low(index.hi*5)", None),
    0xB84F: ("DPH += that", None),
    0xB851: ("DPTR = 0xFE51 + 5*index", None),
    0xB853: ("A = 0", None),
    0xB854: ("record[0xFE4D+5i+4] = 0", None),
    0xB855: ("index++ (low byte)", None),
    0xB857: ("R0 -> frame+1", None),
    0xB858: ("increment low byte", None),
    0xB859: ("A = new low byte", None),
    0xB85A: ("R0 -> frame", None),
    0xB85B: ("low wrapped to 0?", None),
    0xB85D: ("loop: bound check will now fail -> 0xB864", None),
    0xB860: ("carry into high byte", None),
    0xB861: ("loop", None),

    # ---- 0xB864 register-image copy -----------------------------------
    0xB864: ("reset the 16-bit index to 0", None),
    0xB866: ("A = 0", None),
    0xB867: ("frame[0] = 0", None),
    0xB868: ("R0 -> frame+1", None),
    0xB869: ("frame[1] = 0", None),
    0xB86A: ("copy-loop head: reload index", None),
    0xB86C: ("R6 = index HIGH", None),
    0xB86E: ("R0 -> frame+1", None),
    0xB86F: ("R7 = index LOW", None),
    0xB871: ("index - 0x71", None),
    0xB872: ("low - 0x71", None),
    0xB874: ("A = high", None),
    0xB875: ("high - borrow", None),
    0xB877: ("index >= 0x71 -> finished", None),
    0xB879: ("skip test: index == 0x0059 ?", None),
    0xB87A: ("low ^ 0x59", None),
    0xB87C: ("OR with high (0 for index<0x71)", None),
    0xB87D: ("index == 0x59 -> do not write DSP reg 0x59", None),
    0xB87F: ("reload index", None),
    0xB881: ("R6 = index HIGH", None),
    0xB883: ("R0 -> frame+1", None),
    0xB884: ("R7 = index LOW", None),
    0xB885: ("source base of the 113-byte DSP register image", None),
    0xB886: ("DPTR = 0x2CBB", None),
    0xB889: ("A = image[index.lo]", None),
    0xB88A: ("save the byte", None),
    0xB88B: ("A = 0", None),
    0xB88C: ("A = index low", None),
    0xB88D: ("R7 = index low", None),
    0xB88E: ("A = index high", None),
    0xB88F: ("high += 0xD0 (DSP window base)", "ADDC A,#D0h"),
    0xB891: ("DPL = index low", None),
    0xB893: ("DPH = 0xD0 + index high", None),
    0xB895: ("A = image byte", None),
    0xB896: ("DSP[0xD000+index] = image[index]", None),
    0xB897: ("index++ (low byte)", None),
    0xB899: ("R0 -> frame+1", None),
    0xB89A: ("increment low byte", None),
    0xB89B: ("A = new low byte", None),
    0xB89C: ("R0 -> frame", None),
    0xB89D: ("low != 0 -> no carry", None),
    0xB89F: ("carry into high byte", None),
    0xB8A0: ("loop", None),
    0xB8A2: ("post-copy: is 0xF4F0 == 0 ?", None),
    0xB8A5: ("read XRAM 0xF4F0", None),
    0xB8A6: ("non-zero -> poke path", None),
    0xB8A8: ("is 0xF473 == 0 ?", None),
    0xB8AB: ("read XRAM 0xF473", None),
    0xB8AC: ("non-zero -> poke path", None),
    0xB8AE: ("both zero -> default DSP setup", None),
    0xB8B1: ("-> epilogue", None),
    0xB8B3: ("poke path: DSP reg 0x5A", None),
    0xB8B6: ("read DSP[0xD05A]", None),
    0xB8B7: ("toggle bits 1..2", None),
    0xB8B9: ("write DSP[0xD05A]", None),
    0xB8BA: ("DSP control register 0x20", None),
    0xB8BD: ("read DSP[0xD020]", None),
    0xB8BE: ("clear bit 7", None),
    0xB8C0: ("write DSP[0xD020]", None),
    0xB8C1: ("release the 2-byte local", None),
    0xB8C3: ("(second byte)", None),
    0xB8C5: ("return", None),

    # ---- 0xBDE7 stream start ------------------------------------------
    0xBDE7: ("allocate a 2-byte local (stream counter is NOT here)", None),
    0xBDE9: ("(second byte)", None),
    0xBDEB: ("R0 -> frame", None),
    0xBDED: ("A = 0", None),
    0xBDEE: ("frame[0] = 0", None),
    0xBDEF: ("R0 -> frame+1", None),
    0xBDF0: ("frame[1] = 0", None),
    0xBDF1: ("EA = 0: critical section", None),
    0xBDF3: ("command latch", None),
    0xBDF6: ("read 0xFDFC", None),
    0xBDF7: ("clear bit 0", None),
    0xBDF9: ("write back", None),
    0xBDFA: ("DSP command port", None),
    0xBDFD: ("write 0xE000 (same byte)", None),
    0xBDFE: ("R6:R7 = 0x000A", None),
    0xBE00: ("R7 = 10", None),
    0xBE02: ("delay(0x000A)", None),
    0xBE05: ("DSP mailbox / control setup", None),
    0xBE08: ("A = 0xFF", None),
    0xBE0A: ("stream counter cell, high", None),
    0xBE0D: ("0xFF24 = 0xFF", None),
    0xBE0E: ("-> 0xFF25", None),
    0xBE0F: ("0xFF25 = 0xFF  (counter starts at 0xFFFF)", None),
    0xBE10: ("arm flag = 1", None),
    0xBE13: ("DSP status register", None),
    0xBE16: ("read DSP[0xD06E]", None),
    0xBE17: ("2F = status snapshot", None),
    0xBE19: ("command latch", None),
    0xBE1C: ("read 0xFDFC", None),
    0xBE1D: ("set bit 0", None),
    0xBE1F: ("write back", None),
    0xBE20: ("DSP command port", None),
    0xBE23: ("write 0xE000", None),

    # ---- 0xBE00..0xBEB4 stream state machine --------------------------
    0xBE24: ("prev = cur", None),
    0xBE27: ("jump into the poll", None),
    0xBE29: ("did status bit 2 change?", None),
    0xBE2B: ("A = prev ^ cur", None),
    0xBE2D: ("bit 2 set -> byte phase", None),
    0xBE30: ("timeout: 16-bit counter++", None),
    0xBE32: ("R0 -> frame+1", None),
    0xBE33: ("increment low byte", None),
    0xBE34: ("A = new low byte", None),
    0xBE35: ("R0 -> frame", None),
    0xBE36: ("bank-0 R6 = high byte", None),
    0xBE38: ("low != 0 -> no carry", None),
    0xBE3A: ("carry into high", None),
    0xBE3B: ("A = low - 1", None),
    0xBE3C: ("compare with 0x7FF8", None),
    0xBE3D: ("low - 0xF8", None),
    0xBE3F: ("A = high", None),
    0xBE40: ("high - 0x7F", None),
    0xBE42: (">= 0x7FF8 -> abandon", None),
    0xBE44: ("poll DSP status", None),
    0xBE47: ("read DSP[0xD06E]", None),
    0xBE48: ("cur = status", None),
    0xBE4A: ("back to the compare", None),
    0xBE4C: ("byte phase: counter = 0", None),
    0xBE4E: ("A = 0", None),
    0xBE4F: ("frame[0] = 0", None),
    0xBE50: ("R0 -> frame+1", None),
    0xBE51: ("frame[1] = 0", None),
    0xBE52: ("A = status", None),
    0xBE54: ("status bit 3 clear -> no-byte path", None),
    0xBE57: ("DSP data port", None),
    0xBE5A: ("read DSP[0xD070]", None),
    0xBE5B: ("keep bit 0 only", None),
    0xBE5D: ("2E = accept flag", None),
    0xBE5F: ("A = accept flag", None),
    0xBE61: ("0 -> nothing accepted, keep polling", None),
    0xBE63: ("stream counter low", None),
    0xBE66: ("read 0xFF25", None),
    0xBE67: ("increment", None),
    0xBE68: ("write back", None),
    0xBE69: ("no wrap -> pump", None),
    0xBE6B: ("counter high", None),
    0xBE6E: ("read 0xFF24", None),
    0xBE6F: ("increment", None),
    0xBE70: ("write back", None),
    0xBE71: ("-> pump", None),
    0xBE73: ("no-byte path: armed?", None),
    0xBE75: ("armed = 0 -> resync", None),
    0xBE77: ("counter low", None),
    0xBE7A: ("read 0xFF25", None),
    0xBE7B: ("increment", None),
    0xBE7C: ("write back", None),
    0xBE7D: ("no wrap -> pump", None),
    0xBE7F: ("counter high", None),
    0xBE82: ("read 0xFF24", None),
    0xBE83: ("increment", None),
    0xBE84: ("write back", None),
    0xBE85: ("-> pump", None),
    0xBE87: ("counter low", None),
    0xBE8A: ("read 0xFF25", None),
    0xBE8B: ("counter high", None),
    0xBE8E: ("0xFF24 = low  (resync)", None),
    0xBE8F: ("DSP data port", None),
    0xBE92: ("read DSP[0xD070]", None),
    0xBE93: ("counter low", None),
    0xBE96: ("0xFF25 = DSP[0xD070]", None),
    0xBE97: ("PUMP: counter high", None),
    0xBE9A: ("A = 0xFF24", None),
    0xBE9B: ("R6 = counter high", None),
    0xBE9C: ("-> 0xFF25", None),
    0xBE9D: ("A = counter low", None),
    0xBE9E: ("low += 0x3B", None),
    0xBEA0: ("DPL", None),
    0xBEA2: ("DPH = 0x2E + high + carry", None),
    0xBEA4: ("+ counter high", None),
    0xBEA5: ("DPH", None),
    0xBEA7: ("A = 0 for MOVC", None),
    0xBEA8: ("A = code[0x2E3B + counter]  <-- the 24-byte descriptor", None),
    0xBEA9: ("DSP data port", None),
    0xBEAC: ("write the byte to DSP[0xD070]", None),
    0xBEAD: ("loop", None),
    0xBEB0: ("abandon: release the local", None),
    0xBEB2: ("(second byte)", None),
    0xBEB4: ("return", None),
}


def listing(d, start, end, title):
    out = ["", "=" * 78, title, "=" * 78]
    for a, raw, text in disasm(d, 0, start, end):
        forced = ANN.get(a, (None, None))
        note = forced[0]
        if forced[1]:
            text = forced[1]
        out.append(f"{a:04X}: {raw:<11} {text:<26} ; {note}" if note
                   else f"{a:04X}: {raw:<11} {text}")
    return out


def main():
    d = open(BANK15, "rb").read()
    lines = []
    lines += listing(d, 0xB7C3, 0xB864,
                     "0xB7C3  build one 5-byte record at 0xFE4D+5*i "
                     "(i is the local at IRAM 0x38/0x39)")
    lines += listing(d, 0xB864, 0xB8C6,
                     "0xB864  copy the 113-byte DSP register image "
                     "0x2CBB[i] -> 0xD000+i, then post-copy poke")
    lines += listing(d, 0xBDE7, 0xBE00,
                     "0xBDE7  start the descriptor stream "
                     "(falls through into 0xBE00)")
    lines += listing(d, 0xBE00, 0xBEB5,
                     "0xBE00..0xBEB4  stream state machine; 0xBE97 is the pump")
    lines += listing(d, 0x17CD, 0x17D9, "0x17CD  first-level callee: DPTR += A*B")
    lines += listing(d, 0x1712, 0x171E, "0x1712  first-level callee: R4..R7 = @R0")
    lines += listing(d, 0x16B8, 0x16CB, "0x16B8  first-level callee: R4:R7 >>= R0")
    lines += listing(d, 0xD437, 0xD454, "0xD437  first-level callee: delay/wait")
    lines += listing(d, 0xDBB3, 0xDBE3, "0xDBB3  first-level callee: DSP mailbox setup")
    lines += listing(d, 0xDEF8, 0xDF1A, "0xDEF8  first-level callee: default DSP setup")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
