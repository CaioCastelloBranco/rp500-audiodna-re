"""agent_gsp73: classify every call site of the far-storage byte services.

Services (C63):
    0x045B -> bank15 0xD9C2 -> write pointer  XRAM 0x3276/0x3277 (= 0xF0B2)
    0x04A9 -> bank15 0xE6F8 -> read  pointer  XRAM 0x3263/0x3264 (= 0xF12A)
    0x04C1 -> bank15 0xD2A7 -> page refresh   XRAM 0x3265/0x3266 (= 0xF000)
    0x04A3 -> far copy (used by the commit's header writes)

For each LCALL site the script reports
  * the containing function from the C63 inventory (bank/entry/size),
  * whether that function also touches the DSP stream buffer 0x2603,
    the DSP length cells 0x2704/0x2705, or the 0x1483 block-pump cells.

That is the test for "does any storage read feed the DSP stream?".

Run:  python agent_gsp73_storage_sites.py
"""

import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
C63 = os.path.join(os.environ.get("TEMP", "."), "opencode", "c63_flat.bin")
INV = os.path.join(ROOT, "05_evidence", "2026-12-01_c63_inventory.tsv")

SERVICES = {
    "045B": "write-byte",
    "04A9": "read-bytes",
    "04C1": "refresh-page",
    "04A3": "far-copy",
}
STREAM = {"2603", "2704", "2705", "24FD", "14C3", "14C5", "1483"}


def load_inventory():
    funcs = {}
    for r in csv.DictReader(open(INV, encoding="utf-8"), delimiter="\t"):
        b = int(r["bank"])
        e = int(r["entry"], 16)
        funcs[(b, e)] = r
    return funcs


def containing(funcs, bank, off):
    best = None
    for (b, e), r in funcs.items():
        if b != bank:
            continue
        size = int(r["size"])
        if e <= off < e + max(size, 1):
            if best is None or e > best[0]:
                best = (e, r)
    return best[1] if best else None


def main():
    d = open(C63, "rb").read()
    funcs = load_inventory()
    rows = []
    for svc, name in SERVICES.items():
        pat = bytes.fromhex("12 " + svc[:2] + " " + svc[2:])
        for b in range(16):
            blk = d[b * 0x10000:(b + 1) * 0x10000]
            i = 0
            while True:
                j = blk.find(pat, i)
                if j < 0:
                    break
                r = containing(funcs, b, j)
                touches = ""
                if r:
                    tx = set(r["other_xdata"].split())
                    touches = ",".join(sorted(tx & STREAM))
                rows.append([b, "%04X" % j, name,
                             "" if r is None else "%04X" % int(r["entry"], 16),
                             "" if r is None else r["size"],
                             touches])
                i = j + 1
    out = os.path.join(ROOT, "05_evidence", "agent_gsp73_storage_sites.tsv")
    with open(out, "w", newline="") as fh:
        w = csv.writer(fh, delimiter="\t")
        w.writerow(["bank", "site", "service", "func", "func_size",
                    "stream_cells_in_func"])
        w.writerows(rows)

    print("%d sites" % len(rows))
    for r in rows:
        print("bank%-2s %s %-12s func=%-6s size=%-4s stream=%s" % tuple(r))
    hot = [r for r in rows if r[5]]
    print("\nsites whose containing function also touches the DSP stream: %d"
          % len(hot))
    for r in hot:
        print("  bank%-2s %s %-12s func=%s stream=%s" % tuple(r))


if __name__ == "__main__":
    main()
