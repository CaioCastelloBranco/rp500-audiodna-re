"""agent_gsp73: resolve the GSP1101 host-message dispatch table entries.

Model (proved on the RP500, re-proved here on the GSP C63 MOVE_PRESET case):

  * The switch helper `?C?CCASE` pops the return address into DPTR and walks an
    inline table of 3-byte entries `<handler_hi> <handler_lo> <case_value>`,
    comparing byte 2 with the switch variable.  Terminator is `00 00 <hi> <lo>`.
  * The switch variable is the SysEx command byte read from the receive buffer.
  * Each case body is either an `LCALL` to a bank-0/15 service or an `LCALL` to a
    6-byte far-call thunk `<90 hi lo> <02 02 7c>` / `<02 03 xx>` where
    `0x027C + 0x13*k` is the bank-k dispatcher and `0x0200 + 8*k` is
    `MOV P1,#0xF0|k ; RET` (so the low nibble of the immediate is the target
    bank).  The thunk's 16-bit immediate is the offset inside that bank.

This script finds the tables (see agent_gsp73_scan_tables.py), then resolves
each id through up to 3 thunk hops and prints a TSV.

Run:  python agent_gsp73_dispatch.py
"""

import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

DISPATCHERS = {0x027C + 0x13 * k: k for k in range(16)}


def find_tables(d):
    """Return [(bank, offset, [(id, handler), ...], default)]."""
    out = []
    for b in range(len(d) // 0x10000):
        blk = d[b * 0x10000:(b + 1) * 0x10000]
        o = 0
        while o + 24 <= 0x10000:
            ents = []
            p = o
            ok = True
            default = None
            while p + 3 <= 0x10000:
                hi, lo, cid = blk[p], blk[p + 1], blk[p + 2]
                if hi == 0 and lo == 0:
                    if p + 4 <= 0x10000:
                        default = (blk[p + 2] << 8) | blk[p + 3]
                    break
                if ents and cid <= ents[-1][0]:
                    ok = False
                    break
                ents.append((cid, (hi << 8) | lo))
                p += 3
            if ok and len(ents) >= 8:
                out.append((b, o, ents, default))
                o = p + 4
            else:
                o += 1
    return out


def resolve(d, bank, addr, depth=0):
    """Follow LCALL-of-thunk / LJMP / far-call thunk chains."""
    trail = []
    cur_b, cur_a = bank, addr
    crossed = False
    for _ in range(6):
        if crossed:
            break
        blk = d[cur_b * 0x10000:(cur_b + 1) * 0x10000]
        trial = None
        # 90 hi lo 02 dd ee   (MOV DPTR,#t ; LJMP dispatcher)
        if blk[cur_a] == 0x90 and blk[cur_a + 3] == 0x02:
            tgt = (blk[cur_a + 1] << 8) | blk[cur_a + 2]
            disp = (blk[cur_a + 4] << 8) | blk[cur_a + 5]
            if disp in DISPATCHERS:
                trial = (DISPATCHERS[disp], tgt)
        # 12 hi lo  (LCALL; follow only when the target is a far-call thunk)
        if trial is None and blk[cur_a] == 0x12:
            t = (blk[cur_a + 1] << 8) | blk[cur_a + 2]
            tb = d[cur_b * 0x10000 + t:cur_b * 0x10000 + t + 6]
            if (len(tb) == 6 and tb[0] == 0x90 and tb[3] == 0x02
                    and ((tb[4] << 8) | tb[5]) in DISPATCHERS):
                trial = (cur_b, t)
        # 02 hi lo  (LJMP)
        if trial is None and blk[cur_a] == 0x02:
            trial = (cur_b, (blk[cur_a + 1] << 8) | blk[cur_a + 2])
        if trial is None:
            break
        if trial[0] != cur_b:
            crossed = True
        trail.append("%d:%04X" % (cur_b, cur_a))
        if trial[0] == cur_b and trial[1] == cur_a:
            break
        cur_b, cur_a = trial[0], trial[1]
    return cur_b, cur_a, trail


def imgs():
    tmp = os.environ.get("TEMP", ".")
    return [
        ("rp500_v20", os.path.join(ROOT, "01_source_firmware", "rp500_v20.bin")),
        ("gsp_v20", os.path.join(ROOT, "01_source_firmware", "gsp1101_v20.bin")),
        ("gsp_v11", os.path.join(ROOT, "01_source_firmware", "gsp1101_v11.bin")),
        ("gsp_c48", os.path.join(ROOT, "01_source_firmware", "c48_fw.bin")),
        ("gsp_c63", os.path.join(tmp, "opencode", "c63_flat.bin")),
    ]


def main():
    rows = []
    for name, path in imgs():
        if not os.path.exists(path):
            print("skip", name, path)
            continue
        d = open(path, "rb").read()
        if len(d) % 0x10000:
            # c48_fw.bin carries the extra 0x80-byte header: bodies at k*0x10008
            f = bytearray(b"\xff" * 0x100000)
            for k in range(16):
                s = k * 0x10008
                f[k * 0x10000:(k + 1) * 0x10000] = d[s:s + 0x10000]
            d = bytes(f)
        print("=" * 78)
        print(name, "tables:")
        for b, o, ents, default in find_tables(d):
            ids = [e[0] for e in ents]
            if 0x73 not in ids and 0x7A not in ids:
                continue
            print("  bank %d %04X (%d ids, default %s)" %
                  (b, o, len(ents), ("%04X" % default) if default else "-"))
            for cid, h in ents:
                if cid in (0x01, 0x02, 0x39, 0x3A, 0x55, 0x73, 0x74, 0x7A, 0x7E, 0x7F):
                    tb, ta, trail = resolve(d, b, h)
                    rows.append([name, b, "%04X" % o, "%02X" % cid,
                                 "%04X" % h, "%d:%04X" % (tb, ta),
                                 ">".join(trail)])
                    print("    id %02X -> %04X  => bank%d:%04X  %s" %
                          (cid, h, tb, ta, ">".join(trail)))
    out = os.path.join(ROOT, "05_evidence", "agent_gsp73_dispatch.tsv")
    with open(out, "w", newline="") as fh:
        w = csv.writer(fh, delimiter="\t")
        w.writerow(["image", "table_bank", "table_off", "id",
                    "case_thunk", "resolved", "trail"])
        w.writerows(rows)
    print("\nwrote", out)


if __name__ == "__main__":
    main()
