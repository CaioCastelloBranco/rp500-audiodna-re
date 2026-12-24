# RP500 port hooks — where a second stream would attach

**Status:** engineering design derived from static analysis. Nothing flashed.
**Basis:** `rp500_dsp_driver.md`, `gsp1101_user_cab_path.md`, `rp500_far_call_api.md`.

---

## 1. The RP500's stream start points

`LCALL 0xBDE7` (bank 15) starts the 24-byte descriptor stream. Whole-image scan
finds exactly three call sites, all in bank 15:

| Site | Context |
|---|---|
| `0x8AB3` | DSP init after `LCALL 0xB7C3`, delay `D437`, ready `87A1`; followed by `SETB EA/AE/AC` and a mode setup |
| `0xCC03` | inside a DSP re-init with `CLR EA`, ready `87A1`, then `LCALL 89D2` |
| `0xCC13` | a second start immediately after another `87A1`, then `LCALL 0DD9` |

`0xCC03` and `0xCC13` are a paired sequence (start → service call → start), so the
stream is re-armed during DSP reconfiguration, not only at boot.

**The descriptor is fixed.** There is no per-cab descriptor selection: the
24-byte descriptor and the 113-byte register image each occur only in the two
driver copies, the builder is reached only from the two start-up routines, and
`CAB_TYPE` is an ordinary parameter (index 25) whose value cannot index them
(`rp500_dsp_driver.md` §4.1). The user-cab stream is therefore an **addition**
to a fixed initialisation, not a replacement for a per-cab blob.

The descriptor copier `0xB864` is called once, from `0xB7DC` (bank 15).

## 2. Where code can live

| Region | Free bytes | Reachability |
|---|---:|---|
| bank 15 `0xE095` | **0x1F69 (8,041)** | in the service bank — reachable through the `0x0399` dispatcher and by direct `LCALL` |
| bank 15 `0x2A81` | 0x1FF (511) | same |
| bank 1 `0xA030` | 0x5FD0 (24,528) | bank 1 has its own dispatcher (`0x028F`), but its only target is `0xA02A` (a 6-byte "return P1&0Fh" helper) immediately before this run; using the free run needs a new thunk or a direct bank switch |

Conclusion: put the new stream routine in **bank 15 `0xE095`**. That is the only
region that is both large and reachable from every bank through the existing
bank-15 dispatcher (`0x0399`).

## 3. What has to be added (from the GSP, not invented)

| Piece | GSP reference | RP500 equivalent needed |
|---|---|---|
| staged source | XRAM `0x1483`, count `0x14C3` | an XRAM staging area + count |
| stream buffer | XRAM `0x2603` (+3 header) | new buffer (any free XRAM) |
| index / length | `0x24FD` / `0x2704` | two new cells |
| terminator | `0xF5` to `0xD070` | same |
| consumer | interrupt, flag `0x19` | poll on `0xD06E`/`0xD070` is sufficient at first |
| selection | cab index 22 (`CAB_TYPE`), ten user slots | a slot variable + cab-table entries |

## 4. DSPGATE-1 — the two-byte source-base move

The cleanest first experiment is **not a new routine**. The pump builds its
source as `DPTR = 0x2E3B + index` from two immediates at `0xBE9F`/`0xBEA3`.
Change them to `00`/`E1` and the source becomes bank 15 `0xE100`, in the free
run:

```
0xE100..0xE117   copy of the stock 24-byte descriptor
0xE118..         payload (N bytes)
[0xF5]           optional terminator
then to 0xFFFD   verbatim copy of stock code 0x2E53.. for ~7.9 KB
```

No new code, no changed control flow, and the stream is **byte-identical to
stock after the payload**. The `N = 0` build is a verified null patch (its table
is byte-identical to stock `0x2E3B..0x4D38`), so any difference after flashing
it is the harness, not the DSP. Operator sheet with exact bytes and hashes:
`05_evidence/agent_dspgate_patch.md`; full analysis:
`05_evidence/agent_dspgate_report.md`.

**Prepared images (not flashed):** `09_builds/dspgate_1/` holds V0–V5 as both
`.bin` (external programmer) and `.DigBin` (updater), with `MANIFEST.tsv`,
`SHA256SUMS` and an operator README. The recovery path is **not yet proven** on
the unit, so the package is deliberately gated: do not flash V0 until that
precondition is met.

### 4.1 Do not truncate the stream

The S3b candidate hooked `0xBE97`, stopped at N and jumped to `0xBEB0`. That
returns early from a routine whose length is owned by the DSP; the unit then
enumerated as DFU and needed an external reflash. DSPGATE-1 never truncates.
The simulator also shows that a DSP which stops at 24 bytes is survivable: the
host sends 24, takes the bounded `0x7FF8` stall abort (~0.85 s), reaches
`0xBEB0` and returns to the caller.

### 4.2 Alternatives (for later, not the first test)

- **A. Append after `0xBDE7`**: a new routine at `0xE095` that streams a block
  after the descriptor. More code, same DSP question.
- **B. Mode switch inside `0xBE97`**: descriptor mode vs XRAM mode. One edit,
  but it touches the proven path.

## 5. What the hook still needs from elsewhere

- **A way to put bytes in XRAM.** For the gate, the table in code space is
  enough (DSPGATE-1); a full port needs the GSP-style `0x7A` receiver.
- **A way to select it.** A slot variable and (eventually) ten UI entries.
- **Storage.** Now solved at the device level: 1 MB spare on the 2 MB
  SST29AL016 with an in-app SST driver (`2026-12-01_rp500_flash.md`).

## 6. The gate is unchanged — and the old simulator is not evidence

None of this tells us whether the DSP accepts a variable-length block. The
existing uCsim "DSP model" is three expressions that acknowledge **every**
write; it has no DSP core, no coefficients and no notion of a block. The
118,650-byte capture proves only that the host has no length cap. That is the
correct reading of `2026-11-11_ucsim_dspstream_long.md`.

## 7. Bench order

1. **V0 — null patch** (`--length 0`). Must be indistinguishable from stock.
2. **V2 — 512 zeros**, no terminator. Boot/panel/MIDI/audio.
3. **V3 — 512 zeros + `0xF5`**; **V4 — impulse + `0xF5`**; **V5 — 2048 + `0xF5`**.
4. Record every variant before the next; restore stock once to confirm the
   baseline.

Non-negotiable precondition: a **proven** recovery path (T48/TL866II + TSOP-48
adapter + `stock_1mb.bin`). "Audio identical" is **not** a negative — the
tie-break is a stream-end telemetry variant or a bus capture.
