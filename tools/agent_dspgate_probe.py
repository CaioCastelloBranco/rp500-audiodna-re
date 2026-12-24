#!/usr/bin/env python3
"""DSPGATE-1: a no-new-code bench probe for the RP500 DSP block gate.

THE GATE
    The GSP1101 pushes a variable-length, 0xF5-terminated block from XRAM to
    the DSP data port 0xD070.  The RP500 pushes a fixed 24-byte descriptor read
    from code space 0x2E3B and has no length and no terminator.  Nobody has
    shown that the RP500's single AudioDNA2 (72-1002) will consume more than the
    24 bytes the stock host sends.

WHAT THIS SCRIPT IS AND IS NOT
    It is a *patch builder* plus a uCsim harness.  uCsim runs the real 8051
    firmware, but it has NO AudioDNA2 model: the "DSP" is a constant
    acknowledgement (0xD06E bit 2 toggles, bit 3 always set, the accept bit
    reads 1).  Under that model every byte is accepted, always, so the model
    cannot answer the gate.  What it *can* prove is:

      1. the patch emits exactly [24-byte stock descriptor][payload][0xF5?]
         in order, and returns through the stock epilogue;
      2. the patch changes no code path -- two immediate bytes and data in
         bank 15's free run, nothing else;
      3. if the DSP *stops acknowledging* after K bytes (the "reject" model),
         the firmware takes its own bounded stall abort (0x7FF8 polls) and
         continues at the caller.  That is the safety property the bench
         experiment depends on.

    Case 3 is a *model*, not a measurement: it says "a DSP that stops talking
    leaves the host healthy", not "the DSP stops talking".

WHY THERE IS NO GATE ROUTINE
    The previous hardware candidate (s3b) hooked the byte-send entry 0xBE97,
    counted to 512 and jumped to the stock epilogue 0xBEB0.  That *truncates*
    the stock stream.  The unit bricked in the boot DSP stream and needed an
    external flash programmer to recover.

    DSPGATE-1 therefore never truncates and never changes control flow:

        descriptor (24 B, verbatim copy of 0x2E3B)
        payload    (N B, ours)
        bridge     (verbatim copy of code at 0x2E53 ...)

    The stream is source = 0xE100 + index instead of 0x2E3B + index.  Because
    the bridge holds the same bytes the stock source would return, the stream
    is byte-identical to stock from index 24+N onward -- for as long as the
    bridge lasts (~7.9 KB).  The DSP's own willingness to keep acknowledging,
    which is the thing under test, is untouched.

PATCH (bank 15, two bytes, both same-length immediates)
    0xBE9F  3B -> 00        ADD A,#3Bh   -> ADD A,#00h
    0xBEA3  2E -> E1        MOV A,#2Eh   -> MOV A,#0E1h
    (0xBE9E = 24, 0xBEA2 = 74 are unchanged.)

    Nothing else in the image changes except bank-15 free space.

SUCCESS CRITERION (host side, printed by this script)
    For each case: the captured 0xD070 stream starts with the exact 24-byte
    descriptor, continues with the exact payload (or the payload truncated at
    the model's K), and, when a terminator is requested and the model allows
    it, the next byte is 0xF5, after which the stream stops; the routine exits
    through 0xBEB0 and execution resumes at the caller (0x8AB6).

Usage
    python agent_dspgate_probe.py                     # build + 3 model cases
    python agent_dspgate_probe.py --runs 4000
    python agent_dspgate_probe.py --payload zeros --terminator
    python agent_dspgate_probe.py --build-only --out-dir 05_evidence
    python agent_dspgate_probe.py --list-patch         # exact bytes, no run
"""
import argparse
import hashlib
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rp500_ucsim_run import to_ihex  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FW = os.path.join(ROOT, "01_source_firmware", "rp500_v20.bin")
SDCC_BIN = r"C:\Program Files\SDCC\bin"
S51 = os.path.join(SDCC_BIN, "s51.exe")

BANK, NBANKS, PREFIX = 0x10000, 16, 0x2C80
HOOK_BANK = 15

# --- the patch -------------------------------------------------------------
LO_AT, LO_FROM, LO_TO = 0xBE9F, 0x3B, 0x00     # ADD A,#3Bh  -> ADD A,#00h
HI_AT, HI_FROM, HI_TO = 0xBEA3, 0x2E, 0xE1     # MOV A,#2Eh  -> MOV A,#0E1h
TABLE_AT = 0xE100                              # bank 15 free run
DESCRIPTOR_AT, DESCRIPTOR_LEN = 0x2E3B, 24
BRIDGE_AT = 0x2E53                             # byte 25 of the stock stream
FREE_END = 0xFFFE                              # 0xFFFE/0xFFFF are not free

# --- the stock stream / DSP mailbox ---------------------------------------
DSP_STATUS, DSP_DATA, DSP_CMD = 0xD06E, 0xD070, 0xE000
READY_CELL = 0xD0FF          # simulator-only scratch: "byte accepted"
READY_READS = {15: 0xBE57, 14: 0x9A65}   # MOV DPTR,#0D070h -> #0D0FFh

STORE_DONE = 0xBEAD          # the instruction after the 0xD070 store
EPILOGUE = 0xBEB0            # INC 38h ; INC 38h ; RET   (stock exit/abort)
RETURNED = 0x8AB6            # first instruction after LCALL 0BDE7 at 0x8AB3
COUNTER = (0xFF24, 0xFF25)   # stream index, high then low

# model cells (free XRAM, only used inside the simulator)
MARK_EXIT = 0xD0FB           # 1 = reached 0xBEB0
MARK_RET = 0xD0FC            # 1 = reached 0x8AB6


# --------------------------------------------------------------------------
# payloads
# --------------------------------------------------------------------------
def make_payload(kind, n):
    if kind == "zeros":
        return bytes(n)
    if kind == "ff":
        return b"\xff" * n
    if kind == "desc":
        d = open(FW, "rb").read()[HOOK_BANK * BANK + DESCRIPTOR_AT:
                                  HOOK_BANK * BANK + DESCRIPTOR_AT + DESCRIPTOR_LEN]
        return (d * (n // len(d) + 1))[:n]
    if kind == "impulse":
        # 128 taps, signed 32-bit big-endian, GSP-style tap 0 = 0x07FFFFF0
        taps = [0x07FFFFF0] + [0] * 127
        raw = b"".join(t.to_bytes(4, "big") for t in taps)
        return (raw * (n // len(raw) + 1))[:n]
    if kind == "pattern":
        # every byte except 0xF5, so a terminator is unambiguous
        vals = [b for b in range(256) if b != 0xF5]
        return bytes(vals[i % len(vals)] for i in range(n))
    raise ValueError(kind)


# --------------------------------------------------------------------------
# the build
# --------------------------------------------------------------------------
def build(img, payload, terminator, table_at=TABLE_AT, bridge=True):
    """Return (patched image, table bytes, meta dict).  Raises on doubt."""
    assert len(img) == NBANKS * BANK, len(img)
    base = HOOK_BANK * BANK
    out = bytearray(img)

    # 1. the two source-base immediates must be exactly what we expect
    assert out[base + LO_AT] == LO_FROM, hex(out[base + LO_AT])
    assert out[base + HI_AT] == HI_FROM, hex(out[base + HI_AT])
    assert out[base + 0xBE9E] == 0x24 and out[base + 0xBEA2] == 0x74
    out[base + LO_AT] = LO_TO
    out[base + HI_AT] = HI_TO

    # 2. the descriptor must be the known 24 bytes, and 0x2E53 must be code
    desc = bytes(out[base + DESCRIPTOR_AT:base + DESCRIPTOR_AT + DESCRIPTOR_LEN])
    assert desc[0] == 0xC9 and desc[-1] == 0x1F, desc.hex(" ")
    assert bytes(out[base + BRIDGE_AT:base + BRIDGE_AT + 3]) == b"\xe6\x06\x25"

    # 3. the destination must be free and contiguous
    tail = b"\xF5" if terminator else b""
    head = desc + payload + tail
    room = FREE_END - (table_at + len(head))
    if room < 0:
        raise ValueError("payload does not fit in bank 15 free run")
    bridge_bytes = bytes(out[base + BRIDGE_AT:base + BRIDGE_AT + room]) if bridge else b""
    table = head + bridge_bytes

    region = out[base + table_at:base + table_at + len(table)]
    assert all(b == 0xFF for b in region), "destination is not free"
    out[base + table_at:base + table_at + len(table)] = table

    # 4. nothing outside bank 15 may move
    diff = [i for i in range(len(img)) if img[i] != out[i]]
    assert all(i // BANK == HOOK_BANK for i in diff), "patch leaked out of bank 15"

    # 5. the zero-payload build must be a perfect null patch: the whole stream
    #    source is then a byte-identical copy of the stock source region.
    if not payload and not terminator:
        stock = img[base + DESCRIPTOR_AT:base + DESCRIPTOR_AT + len(table)]
        assert table == stock, "N=0 build is not byte-identical to stock"

    meta = {
        "table_at": table_at,
        "desc_len": DESCRIPTOR_LEN,
        "payload_len": len(payload),
        "terminator": bool(terminator),
        "stream_len": len(head),
        "bridge_len": len(bridge_bytes),
        "bridge_until_index": len(head) + len(bridge_bytes),
        "diff_bytes": diff,
    }
    return bytes(out), table, meta


def patch_listing(img, patched, table, meta):
    base = HOOK_BANK * BANK
    lines = []
    lines.append("bank 15 source-base patch (2 bytes)")
    for at, old, new in ((LO_AT, LO_FROM, LO_TO), (HI_AT, HI_FROM, HI_TO)):
        lines.append("  0x%04X  %02X -> %02X   (file 0x%06X)"
                     % (at, old, new, base + at))
    lines.append("")
    lines.append("bank 15 table at 0x%04X (%d bytes = %d descriptor + %d payload%s"
                 % (meta["table_at"], len(table), meta["desc_len"],
                    meta["payload_len"],
                    " + 1 terminator" if meta["terminator"] else ""))
    lines.append("  descriptor 0x%04X..0x%04X  %s"
                 % (meta["table_at"], meta["table_at"] + 23,
                    table[:24].hex(" ")))
    p0 = meta["table_at"] + 24
    pl = meta["payload_len"]
    lines.append("  payload    0x%04X..0x%04X  first 16: %s"
                 % (p0, p0 + pl - 1, table[24:40].hex(" ")))
    if meta["terminator"]:
        lines.append("  0xF5       0x%04X" % (p0 + pl))
    lines.append("  bridge     0x%04X..0x%04X  copy of code 0x2E53.. (stock bytes)"
                 % (meta["table_at"] + meta["stream_len"],
                    meta["table_at"] + len(table) - 1))
    lines.append("")
    lines.append("stream index 0..23        -> stock descriptor (identical)")
    lines.append("stream index 24..%d     -> payload" % (23 + pl))
    lines.append("stream index %d..%d  -> stock bytes again (identity bridge)"
                 % (meta["stream_len"], meta["bridge_until_index"] - 1))
    lines.append("stream index above that -> 0xFF (never reached if the DSP "
                 "stops like stock)")
    lines.append("")
    lines.append("total changed bytes: %d (all in bank 15)" % len(meta["diff_bytes"]))
    # diff_bytes are absolute indices into the image; do not add the bank base
    # again (the earlier display did, and printed 0x1EBE9F for 0x0FBE9F).
    lines.append("changed file offsets: %s%s"
                 % (" ".join("0x%06X" % d for d in meta["diff_bytes"][:6]),
                    " ..." if len(meta["diff_bytes"]) > 6 else ""))
    return "\n".join(lines)


# --------------------------------------------------------------------------
# uCsim
# --------------------------------------------------------------------------
def mov_sites(body, lo, hi):
    return [(i, body[i + 2]) for i in range(lo, hi - 2)
            if body[i] == 0x75 and body[i + 1] == 0x90]


def run_case(patched, runs, model, outdir, verbose=False):
    """model: ('open', None) | ('bounded', k) .  Returns a result dict."""
    kind, k = model
    os.makedirs(outdir, exist_ok=True)
    bodies = [patched[i * BANK:(i + 1) * BANK] for i in range(NBANKS)]
    hexfiles = []
    for i in range(NBANKS):
        p = os.path.join(outdir, "bank%02d.hex" % i)
        open(p, "w").write(to_ihex(bodies[i]))
        hexfiles.append(p)

    # Simulator-only, exactly as the existing harness does it: the accept bit is
    # read from the data port, but a flat XRAM cell cannot be both the port's
    # write register and its read register, so the two ready-flag reads are
    # pointed at a scratch cell that is held at 1.  Three bytes, same length,
    # and only in the simulator's copy of the image (never in the .bin).
    for bank, off in READY_READS.items():
        at = bank * BANK + off
        assert patched[at:at + 3] == b"\x90\xd0\x70", hex(at)
        bodies[bank] = (bodies[bank][:off]
                        + bytes([0x90, READY_CELL >> 8, READY_CELL & 0xFF])
                        + bodies[bank][off + 3:])
        open(hexfiles[bank], "w").write(to_ihex(bodies[bank]))

    # bank switching: exactly as the existing harness does it
    sites = {}
    for i in range(NBANKS):
        for addr, imm in mov_sites(bodies[i], 0, PREFIX):
            sites[addr] = imm & 0x0F
        for addr, imm in mov_sites(bodies[i], PREFIX, BANK):
            sites[addr] = imm & 0x0F

    lines, n = [], 0
    for addr in sorted(sites):
        n += 1
        lines.append("break 0x%04X" % (addr + 3))
        lines.append('commands %d file "%s"'
                     % (n, os.path.basename(hexfiles[sites[addr]])))

    # --- the DSP model -----------------------------------------------------
    # The command port always acknowledges: arm (0xFDFC|1 -> 0xE000) and stop
    # (0xFDFC&~1 -> 0xE000) must be able to complete.
    cmd_ack = ("expression xram[0x%04x]=(xram[0x%04x]^4)|8"
               % (DSP_STATUS, DSP_STATUS))
    n += 1
    lines.append("break xram w 0x%04x" % DSP_CMD)
    lines.append("commands %d %s" % (n, cmd_ack))

    # The data port acknowledges on every write ("open"), or only while the
    # firmware's own stream index is below k ("bounded").  Using the index is
    # what makes the bound per-stream: the routine reloads 0xFF24/0xFF25 with
    # 0xFFFF on every arm, so each stream gets its own k bytes.
    n += 1
    lines.append("break xram w 0x%04x" % DSP_DATA)
    if kind == "open":
        lines.append("commands %d %s" % (n, cmd_ack))
    else:
        lines.append(
            "commands %d expression xram[0x%04x]=((xram[0x%04x]*256+xram[0x%04x])<%d)"
            "?(xram[0x%04x]^4|8):(xram[0x%04x]|8)"
            % (n, DSP_STATUS, COUNTER[0], COUNTER[1], max(k - 1, 0),
               DSP_STATUS, DSP_STATUS))

    # the ready flag always reads as "byte accepted"
    lines.insert(0, "fill xram 0x%04x 0x%04x 0x01" % (READY_CELL, READY_CELL))

    # markers
    n += 1
    lines.append("break 0x%04X" % EPILOGUE)
    lines.append("commands %d expression xram[0x%04x]=1" % (n, MARK_EXIT))
    n += 1
    lines.append("break 0x%04X" % RETURNED)
    lines.append("commands %d expression xram[0x%04x]=1" % (n, MARK_RET))

    # capture the byte that was just stored, and the counter at the exit
    n += 1
    lines.append("break 0x%04X" % STORE_DONE)
    lines.append("commands %d dx 0x%04x 0x%04x" % (n, DSP_DATA, DSP_DATA))
    n += 1
    lines.append("break 0x%04X" % EPILOGUE)
    lines.append("commands %d dx 0x%04x 0x%04x"
                 % (n, COUNTER[0], COUNTER[1]))

    lines += ["run"] * runs
    # final state, after the last run returns to the console
    lines.append("dx 0x%04x 0x%04x" % (MARK_EXIT, MARK_EXIT))
    lines.append("dx 0x%04x 0x%04x" % (MARK_RET, MARK_RET))
    script = os.path.join(outdir, "dspgate.cmd")
    open(script, "w").write("\n".join(lines) + "\n")

    log_path = os.path.join(outdir, "dspgate_out.txt")
    env = dict(os.environ)
    env["PATH"] = SDCC_BIN + os.pathsep + env.get("PATH", "")
    with open(script) as fin, open(log_path, "w") as fout:
        subprocess.run([S51, "-t", "52", "-X", "12M", "bank00.hex"],
                       cwd=outdir, env=env, stdin=fin, stdout=fout,
                       stderr=subprocess.STDOUT, timeout=3600)

    log = open(log_path, "rb").read().decode("utf-8", "replace")
    stream, exits, cur = [], [], None
    for ln in log.splitlines():
        s = ln.strip()
        m = re.match(r"^Stop at 0x([0-9a-f]+):", s)
        if m:
            cur = int(m.group(1), 16)
            continue
        m = re.match(r"^0xff24\s+([0-9a-f]{2})\s+([0-9a-f]{2})", s)
        if m:
            exits.append((int(m.group(1), 16), int(m.group(2), 16)))
            continue
        m = re.search(r"DPTR=\s*0x([0-9a-f]+)\s*@DPTR=\s*0x([0-9a-f]{2})", s)
        if m and cur == STORE_DONE and int(m.group(1), 16) == DSP_DATA:
            stream.append(int(m.group(2), 16))
    # markers, read from the explicit final dumps at the end of the script
    mark = {}
    for name, cell in (("exit", MARK_EXIT), ("ret", MARK_RET)):
        vals = re.findall(r"^0x%04x\s+([0-9a-f]{2})" % cell, log, re.M)
        mark[name] = bool(vals) and int(vals[-1], 16) != 0

    return {
        "stream": stream,
        "exits": exits,
        "mark_exit_seen": mark["exit"],
        "mark_ret_seen": mark["ret"],
        "log": log_path,
    }


# --------------------------------------------------------------------------
def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", default=FW)
    ap.add_argument("--payload", default="zeros",
                    choices=("zeros", "ff", "desc", "impulse", "pattern"))
    ap.add_argument("--length", type=int, default=512)
    ap.add_argument("--terminator", action="store_true",
                    help="append 0xF5 after the payload")
    ap.add_argument("--runs", type=int, default=2600)
    ap.add_argument("--cases", default="open,stop24,full",
                    help="open | stop24 | full   (comma separated)")
    ap.add_argument("--out-dir", default=None,
                    help="where to write the .bin/.DigBin (default: TEMP)")
    ap.add_argument("--build-only", action="store_true")
    ap.add_argument("--list-patch", action="store_true")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    img = open(args.image, "rb").read()
    payload = make_payload(args.payload, args.length)
    patched, table, meta = build(img, payload, args.terminator)

    print("DSPGATE-1  base %s" % os.path.basename(args.image))
    print("  sha256(base)    %s" % sha(args.image))
    print(patch_listing(img, patched, table, meta))
    print()

    if args.list_patch:
        return 0

    out_dir = args.out_dir or os.path.join(
        os.environ.get("TEMP", "."), "opencode", "dspgate")
    os.makedirs(out_dir, exist_ok=True)
    tag = "agent_dspgate_%s%d%s" % (args.payload, args.length,
                                    "f5" if args.terminator else "")
    bin_path = os.path.join(out_dir, tag + ".bin")
    open(bin_path, "wb").write(patched)
    print("wrote %s  sha256 %s" % (bin_path, sha(bin_path)))
    try:
        from digbin_pack import pack
        dig = pack(patched)
        dig_path = os.path.join(out_dir, tag + ".DigBin")
        open(dig_path, "wb").write(dig)
        print("wrote %s  (%d bytes)" % (dig_path, len(dig)))
    except Exception as exc:                  # packing is optional
        print("DigBin pack skipped: %s" % exc)

    if args.build_only:
        return 0

    if not os.path.exists(S51):
        print("FAIL: uCsim not found at %s" % S51)
        return 1

    desc = table[:24]
    f5_index = meta["desc_len"] + meta["payload_len"] if meta["terminator"] else None
    cases = [c.strip() for c in args.cases.split(",") if c.strip()]
    results = {}

    for case in cases:
        if case == "open":
            model, expect = ("open", None), "open"
        elif case == "stop24":
            model, expect = ("bounded", 24), "24"
        elif case == "full":
            model, expect = ("bounded", meta["stream_len"]), "full"
        else:
            print("unknown case", case)
            return 2
        print("\n=== case %s : DSP model = %s ==="
              % (case, "accepts everything" if model[0] == "open"
                 else "stops acknowledging after %d data writes" % model[1]))
        res = run_case(patched, args.runs, model,
                       os.path.join(out_dir, case), verbose=args.verbose)
        s = res["stream"]
        results[case] = res
        print("  bytes captured at 0xD070 : %d" % len(s))
        if s:
            print("  first 32                 : %s"
                  % " ".join("%02X" % b for b in s[:32]))
        print("  descriptor exact         : %s"
              % (s[:24] == list(desc) if len(s) >= 24 else False))
        n_pay = min(meta["payload_len"], max(0, len(s) - 24))
        pay_ok = s[24:24 + n_pay] == list(payload[:n_pay])
        print("  payload bytes in order   : %s (%d/%d seen)"
              % (pay_ok, n_pay, meta["payload_len"]))
        if meta["terminator"]:
            f5_ok = len(s) > f5_index and s[f5_index] == 0xF5
            after = len(s) - (f5_index + 1)
            print("  0xF5 at stream index %-3d : %s (bytes after it: %d)"
                  % (f5_index, f5_ok, after))
        print("  reached 0xBEB0 (exit)    : %s" % res["mark_exit_seen"])
        print("  resumed at 0x8AB6        : %s" % res["mark_ret_seen"])
        if res["exits"]:
            hi, lo = res["exits"][0]
            print("  counter at first exit    : 0x%02X%02X" % (hi, lo))
        if args.verbose:
            print("  log:", res["log"])

    # --- verdict -----------------------------------------------------------
    print("\n=== verdict (host side only) ===")
    ok = True
    for case, res in results.items():
        s = res["stream"]
        need = 24 if case == "stop24" else meta["stream_len"]
        if case == "open":
            # the open model never stops, so only the first pass is checked
            head = s[:need]
            d_ok = head[:24] == list(desc)
            pay_ok = head[24:24 + meta["payload_len"]] == \
                list(payload[:meta["payload_len"]])
            good = d_ok and pay_ok and res["mark_ret_seen"]
            print("  open   : first %d bytes = descriptor + payload: %s "
                  "(stream not bounded: %d bytes captured); return=%s"
                  % (need, d_ok and pay_ok, len(s), res["mark_ret_seen"]))
            ok = ok and good
            continue
        passes = len(s) // need if need else 0
        exact = len(s) == passes * need
        pl = meta["payload_len"]
        pn = min(pl, max(need - 24, 0))      # stop24 carries no payload
        d_ok = passes > 0 and all(s[i * need:i * need + 24] == list(desc)
                                 for i in range(passes))
        pay_ok = passes > 0 and all(
            s[i * need + 24:i * need + 24 + pn] == list(payload[:pn])
            for i in range(passes))
        term_ok = True
        if meta["terminator"]:
            term_ok = passes > 0 and all(s[i * need + 24 + pn] == 0xF5
                                         for i in range(passes))
        good = d_ok and pay_ok and term_ok and exact and passes >= 1 and \
            res["mark_exit_seen"] and res["mark_ret_seen"]
        print("  %-6s : %4d bytes = %d pass(es) x %d; descriptor exact=%s; "
              "payload in order=%s; terminator=%s; stream ends exactly at %d=%s; "
              "exit=%s return=%s"
              % (case, len(s), passes, need, d_ok, pay_ok,
                 ("0xF5" if meta["terminator"] else "n/a"), need, exact,
                 res["mark_exit_seen"], res["mark_ret_seen"]))
        ok = ok and good
    print("\nSimulator harness: %s" % ("PASS" if ok else "FAIL"))
    print("NOTE: 'PASS' means the host side and the patch are correct. It says "
          "nothing about what a real AudioDNA2 does with the bytes; uCsim has "
          "no DSP model.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
