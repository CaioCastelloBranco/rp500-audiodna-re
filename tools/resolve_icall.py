#!/usr/bin/env python3
"""Resolve Keil ?C?ICALL2 indirect calls to concrete targets.

?C?ICALL2 is `CLR A ; JMP @A+DPTR`, so an indirect call jumps to whatever DPTR
holds at the call site.  Keil builds that address from one or more code tables:

    MOV DPTR,#base          ; level 1
    CLR A ; MOVC A,@A+DPTR  ; read byte 0
    ...
    MOV 82h,A ; MOV 83h,Rn  ; DPTR := level-2 pointer
    MOV A,#4 ; MOVC A,@A+DPTR
    MOV A,#5 ; MOVC A,@A+DPTR
    MOV 82h,A ; MOV 83h,Rn  ; DPTR := target
    LCALL ?C?ICALL2

The resolver starts at the nearest preceding `MOV DPTR,#imm` whose disassembly
ends exactly on the call site (so the alignment is provable), then emulates A,
DPTR and R4-R7 through the block.  Branches abort the straight-line assumption.

Usage:
    python resolve_icall.py [--banks 0-15] [--out file.tsv]
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from d51 import disasm  # noqa: E402

BANK = 0x10000
ICALL2 = 0x188A          # CLR A ; JMP @A+DPTR, replicated in every bank
LIB_LO, LIB_HI = 0x0F00, 0x1B00
BRANCH = ("SJMP", "LJMP", "AJMP", "JZ", "JNZ", "JC", "JNC", "JB", "JNB",
          "JBC", "CJNE", "DJNZ", "RET", "RETI")


def find_sites(b):
    hi, lo = ICALL2 >> 8, ICALL2 & 0xFF
    return [i for i in range(len(b) - 2)
            if b[i] == 0x12 and b[i + 1] == hi and b[i + 2] == lo]


def emulate(code, start, end):
    dptr = None
    a = None
    regs = [None] * 8
    ins = list(disasm(code, 0, start, end))
    if not ins or ins[-1][0] + len(ins[-1][1].split()) != end:
        return None, "unaligned"
    for addr, raw, text in ins:
        op = text.split()[0] if text else ""
        if op == "MOV" and text.startswith("MOV DPTR,#"):
            dptr = int(text.split("#")[1].rstrip("h"), 16)
        elif op == "MOV" and text.startswith("MOV A,#"):
            a = int(text.split("#")[1].rstrip("h"), 16)
        elif op == "MOV" and text.startswith("MOV A,R") and text[7:].isdigit():
            a = regs[int(text[7:])]
        elif op == "MOV" and text.startswith("MOV R") and text[5:6].isdigit():
            n = int(text[5])
            if text.endswith(",A"):
                regs[n] = a
            elif ",#" in text:
                regs[n] = int(text.split("#")[1].rstrip("h"), 16)
            else:
                regs[n] = None
        elif op == "MOV" and text.startswith("MOV 82h,"):
            if text.endswith(",A"):
                dpl = a
            else:
                dpl = None
            if dpl is not None and dptr is not None:
                dptr = (dptr & 0xFF00) | dpl
            else:
                dptr = None
        elif op == "MOV" and text.startswith("MOV 83h,"):
            if text.endswith(",A"):
                dph = a
            elif text.startswith("MOV 83h,R"):
                dph = regs[int(text[9])]
            else:
                dph = None
            if dph is not None and dptr is not None:
                dptr = (dph << 8) | (dptr & 0xFF)
            else:
                dptr = None
        elif op == "MOVC":
            if dptr is not None and a is not None:
                p = dptr + a
                a = code[p] if 0 <= p < len(code) else None
            else:
                a = None
        elif op == "CLR" and text == "CLR A":
            a = 0
        elif op == "INC" and text == "INC A":
            a = None if a is None else (a + 1) & 0xFF
        elif op == "DEC" and text == "DEC A":
            a = None if a is None else (a - 1) & 0xFF
        elif op == "MOVX":
            a = None
        elif op in BRANCH:
            return None, "branch"
    return dptr, None


def resolve(code, site):
    # nearest MOV DPTR,#imm whose disassembly ends exactly at the site
    for back in range(3, 160):
        start = site - back
        if start < 0 or code[start] != 0x90:
            continue
        dptr, why = emulate(code, start, site)
        if dptr is not None:
            return dptr, start
    return None, None


def plausible(code, tgt):
    if not (0 < tgt < len(code)):
        return False
    if LIB_LO <= tgt < LIB_HI:
        return False
    if code[tgt] in (0x00, 0xFF):
        return False
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", default="rp500_v20.bin")
    ap.add_argument("--banks", default="0-15")
    ap.add_argument("--out", default=os.path.join(
        ROOT, "05_evidence", "2026-12-01_icall_targets.tsv"))
    args = ap.parse_args()

    raw = open(os.path.join(ROOT, "01_source_firmware", args.image), "rb").read()
    rows = []
    for k in range(16):
        b = raw[k * BANK:(k + 1) * BANK]
        sites = find_sites(b)
        if not sites:
            continue
        res = miss = 0
        for s in sites:
            tgt, start = resolve(b, s)
            if tgt is not None and plausible(b, tgt):
                rows.append((k, "%04X" % s, "%04X" % tgt, "%04X" % start))
                res += 1
            else:
                miss += 1
        print("bank %02d: %3d sites, %3d resolved, %3d unresolved"
              % (k, len(sites), res, miss))

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("bank\tsite\ttarget\tdptr_set_at\n")
        for r in rows:
            fh.write("\t".join(str(x) for x in r) + "\n")
    print("\nresolved %d targets -> %s" % (len(rows), args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
