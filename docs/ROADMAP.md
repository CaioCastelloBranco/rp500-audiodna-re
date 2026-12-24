# Roadmap — reverse all the code

**Created:** 2026-12-01
**Basis:** `00_master/ALL_WE_KNOW.md` §10, revised with what Phase 0/1 actually cost.
**Pace:** a personal project, worked in comfortable sessions. Estimates are given
in *focus-days* (≈6 h of uninterrupted work) and in *calendar* at **~8 h/week**.
Multiply calendar by 2 for ~4 h/week, divide by 2.5 for ~20 h/week.

---

## 1. At a glance

| Phase | Goal | Primary output | Focus-days | Calendar @ 8 h/wk |
|---|---|---|---:|---:|
| **0** | Freeze the corpus | `CORPUS_MANIFEST.md`, `corpus_manifest.sha256` | 0.5 | **done** |
| **1** | Disassembly pipeline | per-bank function tables, `dsp_driver.md` | 3–4 | 4–6 weeks |
| **2** | Subsystem map | 7 subsystem pages | 8–10 | 10–14 weeks |
| **3** | Cross-product diff | platform vs product map | 4–5 | 6–8 weeks |
| **4** | Data structures | struct pages + parsers | 4–5 | 6–8 weeks |
| **5** | Protocols | protocol specs + reference codecs | 3–4 | 5–6 weeks |
| **6** | DSP side | host-port model; microcode answer | 5–15 **or open** | open-ended |
| **7** | Docs + verification | claims ledger, final table | 2 + ongoing | continuous |

**Through Phase 5: ~25–32 focus-days ≈ 8–10 months at 8 h/week.** Phase 6 is
the only genuinely unbounded item, and it is the project's one real gate.

---

## 2. Phase detail

### Phase 0 — freeze the corpus ✅
Done 2026-12-01. Whole-tree manifest (818 files) + corpus manifest (81 files),
SHA-256 verified, `rp500_v20.bin` pinned hash matched. Tool versions recorded.

### Phase 1 — disassembly pipeline (3–4 days)
- [x] bank 15 of `rp500_v20.bin` imported, seeded, analyzed (454 functions)
- [x] function table exported: `05_evidence/2026-12-01_bank15_functions.tsv`
- [x] DSP driver page written: `06_deliverable/rp500_dsp_driver.md`
- [x] **all 16 banks swept**: 14,903 entries / 9,836 logical functions on the 12.2 pipeline, one table
      (`05_evidence/2026-12-01_rp500_inventory.tsv`; 12.1.4 baseline kept)
- [x] cross-bank structure: per-bank entry at `0x006B` → bootstrap `0x22FB`,
      driver confined to banks 14/15 (`05_evidence/2026-12-01_allbanks.md`)
- [x] **toolchain identified: Keil C51**; 1,118 runtime routines named from
      `at51 libfind` (13.1 % of clean functions), runtime replicated per bank
      (`05_evidence/2026-12-01_keil_c51.md`)
- [ ] vectors and reset path documented from the partial bank-0 table
- [ ] names for the platform prefix and bank-switch stubs
- [x] **indirect calls resolved and measured**: 187 `?C?ICALL2` sites, 54
      resolvable, but they collapse to **9** shared dispatch stubs — +1 function
      in bank 5, so reachability is *not* the bottleneck
      (`05_evidence/2026-12-01_icall_resolution.md`)
- [ ] **merge fragments into parent functions** — done analytically:
      14,903 blocks → **9,836 logical functions** (34.0 % reduction), the
      Ghidra database untouched (`05_evidence/2026-12-01_fragment_merge.md`)
- **Output:** `06_deliverable/rp500_dsp_driver.md`, `05_evidence/2026-12-01_*.md`
- **Risk:** none technical — it is mechanical. Long tail: naming functions.

### Phase 2 — subsystem map (8–10 days)
**Progress:** boot/banking page written (`06_deliverable/rp500_boot_banking.md`);
DSP driver page done (`06_deliverable/rp500_dsp_driver.md`); preset/MIDI dispatch
page written (`06_deliverable/rp500_preset_dispatch.md`, 31-case table at bank 7
`0x698D`).

Seven pages, one per subsystem, each with addresses + a reproducing script:
1. Boot/init (reset, bank switch, 113-byte DSP init, flash self-check) — 1.5 d
2. DSP driver (`0xD070` stream, `0xD06E` handshake, `0xE000`, descriptor) — 2 d
3. Preset/bulk protocol (gdigi IDs, `MOVE_PRESET`) — 1.5 d
4. UI/menu (cab list, test mode strings) — 1.5 d
5. Storage (2 MB SST29AL016; driver found; exact preset map) — 0.5 d
6. USB/MIDI (TAS1020B side, MIDI dispatch) — 1 d
7. Cab engine (factory table, descriptors, user-cab path) — 1 d
- **Depends on:** Phase 1 tables.
- **Risk:** the USB side may live partly in the TAS1020B's own ROM (not on the
  8051); that would cap what static analysis can say. Note it, don't force it.

### Phase 3 — cross-product diff (4–5 days)
**Progress:** all four products swept (RP500, RP1000, RP355, GSP v11 and C63).
RP500↔RP1000 share **43.6 %** of distinct bodies (21.1 % of bytes) and **95.7 % of
the shared bodies sit at identical addresses**: banks **8–13 are shared
platform**, 0–7 and 14–15 product. RP355 and the GSP1101 share only the C51
runtime (~2–3 %), and GSP v11↔C63 also share only the runtime (2.9 %) — full
rebuilds. (`05_evidence/2026-12-01_cross_product.md`)

- Align RP500 / RP1000 / RP355 / GSP1101 by function fingerprint, not offset.
- Mark shared platform routines vs product code.
- Known head start: the coefficient loader is shared; only the counter cell differs.
- **Output:** `06_deliverable/platform_vs_product.md` + diff script.
- **Risk:** the images are different builds of different products; some functions
  will have no counterpart. Budget for "unmatched" rather than 1:1.

### Phase 4 - data structures (4-5 days)
**Progress:** the GSP parameter model is extracted — 176 indexed parameters
(bank 8 `0xD800`–`0xEA00`) — and the three cabinet label tables (44 internal,
22 factory display, 32 with user slots). The model proves there are **no
per-cab EQ parameters**: `CAB_TYPE` and `CAB_EN_XLR_LPF` only, with a separate
`EQ_*`/`AMPEQ_*` block. Remaining: the record stride around the name block
(type/range/default), the RP500↔GSP parameter-table diff, and the preset record
layout.
On the RP500 side the 28-name cabinet table (bank 4 `0x478E`) and its 27-entry
cab-ID array (bank 7 `0x51A0`, IDs 570-626) are extracted; `JUMBO AC` has no ID.
- Preset record layout (protocol + firmware tables).
- Cab table entries, the 24-byte descriptor, the 113-byte init block field by field.
- Parameter model cross-checked against OpenGSP's `Hmg.Device.Params` dump.
- **Output:** one struct page per structure + a parser that round-trips.
- **Risk:** OpenGSP is third-party (licence check before copying data wholesale).

### Phase 5 - protocols (3-4 days)
**Progress:** the user-cab host path is decoded in the corrected GSP coordinates
(`06_deliverable/gsp1101_user_cab_path.md`): staging `0x1483` → buffer `0x2603`,
index `0x24FD`, length `0x2704`, `0xF5` terminator, interrupt-driven at `0x2F1A`;
staging copy at bank 15 `0xD7F7`. The RP500 port needs four host-side additions,
not one.

The GSP's cabinet tables are extracted (`06_deliverable/gsp1101_cab_tables.md`):
44 internal names (bank 11 `0xEC25`), 22 factory display names (bank 5 `0x6FED`)
and 32 display entries with `USER 1..10` prepended (bank 5 `0x7021`). Ten user
slots share one index space across UI, storage and DSP selection.
- `.DigBin` (already byte-exact — verify only).
- MIDI/SysEx update (handshake, `0x7A`/`0x73`, Super7, checksum).
- User-cab wire format, cross-checked against OpenGSP (`122`/`115`).
- GSP editor protocol message map.
- **Output:** specs + reference codecs with self-tests.
- **Note:** much of this is already recovered; this phase is mostly consolidation.

### Phase 6 — DSP side (5–15 days, or open)
Three sub-questions, in order of cheapness:
1. **Is there host-loaded microcode anywhere in the corpus?** (1–2 d; a scan.)
2. **Host-port model**: commands, registers, stream semantics (3–5 d, from the
   existing code + GSP comparison).
3. **Does the RP500 DSP convolve?** — *not a static question*. Needs a bus
   capture or a bench measurement (see §4). Static work cannot close it.
- **Output:** `06_deliverable/dsp_host_port.md` + an explicit "cannot determine
  statically, here is the experiment" section.

### Phase 7 — docs + verification (2 days + ongoing)
- One page per subsystem; every claim linked to a script.
- Extend `audit_claims.py` as claims land (it is the regression suite).
- Final proven / inferred / open table.

---

## 3. Suggested first five sessions

| Session | Work | Result |
|---|---|---|
| 1 | Finish bank 15: export table, name the driver, write `dsp_driver.md` | Phase 1 checkpoint |
| 2 | Banks 14 and 0 (the two other first-class banks) | cross-check the driver |
| 3 | Remaining banks, one pass | full function inventory |
| 4 | Boot/init page | Phase 2 starts |
| 5 | Storage page (device + driver identified; exact map open) | one more subsystem closed |

---

## 4. Things that would shorten the road (you offered "anything")

| Item | What it buys | Phase |
|---|---|---|
| Logic analyzer (≥8 ch, ≥50 MS/s) + probe on U25's bus | Settles `0xD070` semantics and the CPLD broadcast question — the real gate | 6 |
| CPLD netlist / GSP1101 or RP500 schematic | Bus topology, chip select, whether `0xD070` is broadcast | 6 |
| A second (donor) GSP1101 or RP500 board | Non-destructive bus capture without risking the working unit | 6 |
| IDA Pro with an 8051 loader, or Binary Ninja | Second opinion on function boundaries; not required | 1–2 |
| Public datasheet for the AudioDNA2 core | Would answer the ISA/microcode question outright (none found so far) | 6 |

None of these are needed for Phases 1–5. They only matter at the gate.

---

## 5. Ground rules carried forward

1. Static first; nothing flashed in this phase.
2. "Not demonstrated" ≠ "impossible"; negatives get the same evidence standard.
3. Every claim gets a script that re-derives it.
4. Vendor artifacts stay private.
5. `verify_all.py` stays green; commit the analysis, not the build experiments.
