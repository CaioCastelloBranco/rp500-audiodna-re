#!/usr/bin/env python3
"""Enumerate the RP500 far-call API across **all** dispatcher families.

Every bank contains a replicated thunk table of the form

    MOV DPTR,#target
    LJMP <dispatcher>

where the dispatcher selects the *target* bank.  The dispatcher table lives in
bank 0 at ``0x027C + 0x13*k`` for ``k = 0..15``:

    MOV A,P1 ; ANL A,#0Fh ; SWAP A ; RR A
    PUSH ACC ; MOV A,#02h ; PUSH ACC
    PUSH DPL ; PUSH DPH
    LJMP 0x0200 + 8*k

``0x0200 + 8*k`` is a ``MOV P1,#imm ; RET`` stub; the immediate's low nibble is
the bank it selects.  On the RP500 that is ``0xF0|k``, but the stub byte is the
authority (the RP1000 keeps the same table shape with ``0xF1..0xFF`` and no
bank-0 dispatcher).  So a thunk's target executes in the selected bank and
returns through the pushed ``0x0200 + caller_bank*8`` stub.

Three consequences that earlier notes got wrong or stated too narrowly:

* There are **16** dispatchers (bank 0 through bank 15), not 15.
* ``0x0399`` is the **bank-15** dispatcher (stub ``0x0278`` = ``MOV P1,#FFh``).
  The 95 targets reached through it really do run in bank 15; that is the
  service-bank API.  It is a subset of the far-call surface, not the whole of it.
* The replicated block is **508 thunks per bank of origin** (8,128 total),
  spanning 13 target banks.  ``0x03AC`` is a computed-jump helper, not a
  bank selector.

Usage:
    python far_call_targets.py [--image rp500_v20.bin] [--target-bank 15]
                               [--emit-seeds out.txt] [--all-out thunks.tsv]
                               [--inventory inventory.tsv]
                               [--classify-out targets.tsv]
"""
import argparse
import collections
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BANK = 0x10000
FIRST_DISPATCHER = 0x027C
DISPATCHER_STRIDE = 0x13
DISPATCHER_PROLOGUE = bytes.fromhex("e5 90 54 0f c4 03 c0 e0 74 02 c0 e0 c0 82 c0 83")


def normalize(raw, nbanks, shift):
    """Return an image whose offsets equal CPU addresses.

    ``shift`` is file_offset - cpu_address, i.e. add it to a CPU address to get
    the byte's offset in the file.  The RP1000 stores each bank 8 bytes early
    (shift = -8), like the GSP's ``k*0x10008`` layout.
    """
    if not shift:
        return raw
    out = bytearray(b"\xff" * len(raw))
    for k in range(nbanks):
        src_off = k * BANK + shift
        dst_off = 0
        if src_off < 0:
            dst_off = -src_off
            src_off = 0
        n = min(BANK - dst_off, len(raw) - src_off)
        if n > 0:
            out[k * BANK + dst_off:k * BANK + dst_off + n] = raw[src_off:src_off + n]
    return bytes(out)


def find_dispatchers(raw):
    """Return {dispatcher_offset: target_bank} by matching the prologue in bank 0."""
    b0 = raw[:BANK]
    found = {}
    for off in range(len(b0) - len(DISPATCHER_PROLOGUE) - 2):
        if b0[off:off + len(DISPATCHER_PROLOGUE)] != DISPATCHER_PROLOGUE:
            continue
        j = off + len(DISPATCHER_PROLOGUE)
        if b0[j] != 0x02:
            continue
        dest = (b0[j + 1] << 8) | b0[j + 2]
        if dest < 0x0200 or dest > 0x0278 or (dest - 0x0200) % 8:
            continue
        # Stub: MOV P1,#imm ; RET.  Its low nibble is the selected bank.
        if b0[dest] != 0x75 or b0[dest + 1] != 0x90 or b0[dest + 3] != 0x22:
            continue
        found[off] = (b0[dest + 2] & 0x0F, dest)
    return found


def scan(raw, nbanks, dispatchers):
    """Return {source_bank: [(thunk_offset, target, target_bank), ...]}."""
    out = collections.defaultdict(list)
    for k in range(nbanks):
        b = raw[k * BANK:(k + 1) * BANK]
        for i in range(len(b) - 5):
            if b[i] != 0x90 or b[i + 3] != 0x02:
                continue
            disp = (b[i + 4] << 8) | b[i + 5]
            if disp in dispatchers:
                out[k].append((i, (b[i + 1] << 8) | b[i + 2],
                               dispatchers[disp][0]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", default="rp500_v20.bin")
    ap.add_argument("--file-offset", type=int, default=0,
                    help="file_offset - cpu_address; RP1000 uses -8")
    ap.add_argument("--target-bank", type=int, default=15,
                    help="bank whose targets --emit-seeds / --classify-out use (default 15)")
    ap.add_argument("--emit-seeds")
    ap.add_argument("--all-out", help="write every thunk as a TSV")
    ap.add_argument("--inventory")
    ap.add_argument("--classify-out")
    args = ap.parse_args()

    path = args.image if os.path.isabs(args.image) else os.path.join(
        ROOT, "01_source_firmware", args.image)
    raw = open(path, "rb").read()
    nbanks = len(raw) // BANK
    raw = normalize(raw, nbanks, args.file_offset)

    dispatchers = find_dispatchers(raw)
    offs = sorted(dispatchers)
    if offs and offs != [offs[0] + DISPATCHER_STRIDE * k for k in range(len(offs))]:
        print("WARNING: dispatcher offsets are not contiguous from 0x%04X"
              % offs[0])
    per = scan(raw, nbanks, dispatchers)

    print("banks: %d" % nbanks)
    print("dispatchers: %d" % len(dispatchers))
    for off in offs:
        bank, stub = dispatchers[off]
        print("  %04X -> bank %2d   stub %04X  (MOV P1,#%02Xh)"
              % (off, bank, stub, raw[stub + 2]))

    thunks_by_target = collections.Counter()
    distinct_by_target = collections.defaultdict(set)
    for sb, rows in per.items():
        for _off, t, tb in rows:
            thunks_by_target[tb] += 1
            distinct_by_target[tb].add(t)

    counts = {sb: len(rows) for sb, rows in per.items()}
    print("thunks per source bank: %s"
          % {"%02d" % k: counts[k] for k in sorted(counts)})
    print("total thunks: %d" % sum(counts.values()))
    print("target bank: thunks / distinct targets")
    for tb in sorted(thunks_by_target):
        print("  bank %2d: %4d / %3d"
              % (tb, thunks_by_target[tb], len(distinct_by_target[tb])))

    # The naming distinction that matters for the service-bank API.
    api = distinct_by_target.get(15, set())
    print("bank-15 API (0x0399 subset): %d distinct targets" % len(api))
    print("all bank-relative targets: %d"
          % len(set().union(*distinct_by_target.values())))

    # Sanity: the replicated table should be identical in every source bank.
    if per:
        base = sorted(per[0])
        identical = all(sorted(per[sb]) == base for sb in per)
        print("same thunk offsets in every source bank: %s" % identical)

    targets = distinct_by_target.get(args.target_bank, set())
    if args.emit_seeds:
        with open(args.emit_seeds, "w", encoding="utf-8", newline="\n") as fh:
            for t in sorted(targets):
                fh.write("%04X\n" % t)
        print("wrote %d bank-%d seeds to %s"
              % (len(targets), args.target_bank, args.emit_seeds))

    if args.all_out:
        with open(args.all_out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("source_bank\tthunk_offset\ttarget\ttarget_bank\n")
            for sb in sorted(per):
                for off, t, tb in sorted(per[sb]):
                    fh.write("%02d\t%04X\t%04X\t%02d\n" % (sb, off, t, tb))
        print("wrote %s" % args.all_out)

    if args.inventory and os.path.exists(args.inventory):
        known = {}
        rows = {}
        for line in open(args.inventory, encoding="utf-8").readlines()[1:]:
            p = line.rstrip("\n").split("\t")
            if p[0] == "%02d" % args.target_bank:
                known[p[1]] = p[2]
                rows[p[1]] = p
        missing = [t for t in targets if "%04X" % t not in known]
        print("targets already functions in bank %d: %d"
              % (args.target_bank, len(targets) - len(missing)))
        print("targets NOT in the bank-%d inventory: %d"
              % (args.target_bank, len(missing)))
        print("  " + " ".join("%04X" % t for t in sorted(missing)[:24]) +
              (" ..." if len(missing) > 24 else ""))

        if args.classify_out:
            with open(args.classify_out, "w", encoding="utf-8", newline="\n") as fh:
                fh.write("target\tname\tsize\tdsp_reads\tdsp_writes\t"
                         "e000_writes\tother_xdata\n")
                for t in sorted(targets):
                    key = "%04X" % t
                    r = rows.get(key)
                    if r:
                        fh.write("\t".join([key, r[2], r[3], r[11], r[12],
                                            r[13], r[14]]) + "\n")
                    else:
                        fh.write("\t".join([key, "(missing)", "", "", "", "", ""]) + "\n")
            print("wrote %s" % args.classify_out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
