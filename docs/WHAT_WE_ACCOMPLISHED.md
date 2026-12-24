# What we accomplished — RP500 / GSP1101, as of 2026-12-01

This is the consolidated handoff. It states what is proven, what is inferred,
what was corrected, and what is still open. Every claim below has a reproducing
script or a byte-level check in `04_analysis_scripts/` and the audit.

---

## 1. The question, and the short answer

**Question:** can the GSP1101's user-cabinet (user-IR) feature be ported to the
RP500 by patching its firmware?

**Answer:** not as a firmware-only port today. The host side, storage,
selection model and transport are now mapped, and a safe experimental patch
exists. The one blocker is a **DSP fact** that static analysis cannot settle:
whether the RP500's AudioDNA2 accepts a variable-length block and convolves
with it. That needs the bench (or a bus capture), not more disassembly.

---

## 2. Method and reproducibility

- **Corpus:** 81 vendor files; pinned `rp500_v20.bin`
  `sha256 718fda7de9206838d5e4945d7cff0c890c3573dc68c81142df23f7dab765fa11`.
- **RP500 inventory of record:** 16 banks, 14,903 entries → **9,836 logical
  functions** (`2026-12-01_rp500_inventory.tsv`,
  `2026-12-01_rp500_logical_functions.tsv`).
- **GSP:** bodies at `k·0x10008`; corrected flat image applied everywhere.
- **Tests:** `audit_claims.py` **166/166**, `verify_all.py` **253/253**,
  `prove_claims.py` **12/12**.
- Static only; nothing was flashed and no device was touched.

---

## 3. The RP500, what we now know

### 3.1 Far-call surface

- Bank 0 holds **16 dispatchers** at `0x027C + 0x13·k` (`k = 0…15`), each ending
  `LJMP 0x0200+8k`, where that stub is `MOV P1,#F0h|k ; RET`.
- Every bank carries **508 thunks** (`MOV DPTR,#target ; LJMP dispatcher`),
  **8,128** total, **502** distinct target offsets.
- The **95** targets reached through `0x0399` run in **bank 15** (1,520
  references) and are the service-bank API.
- Corrected from an earlier "15 dispatchers / 95 thunks" model; `0x03AC` is a
  computed-jump helper, not a selector.

### 3.2 DSP initialisation — fixed, not per-cab

- The RP500 sends **one fixed pair** of blobs at start-up:
  - **113-byte register image**: bank 15 `0x2CBB` → DSP `0xD000+i`, hole at
    `0x59`;
  - **24-byte descriptor**: bank 15 `0x2E3B` → `0xD070`.
- Each occurs **exactly twice** (bank 14 twins), not once per cabinet.
- Builder: `0xB7C3` → `0xB864` → `0xBDE7`; **3 + 3** call sites, all in the two
  start-up routines.
- `0x2E2C[0] = 0xD000`; `0xB7E0` is `25 E0` = `ADD A,ACC` (the decode trap).
- **There is no per-cab descriptor selection.** `CAB_TYPE` is an ordinary
  parameter, later.

### 3.3 Parameter model

- **104 × 18-byte** name slots at bank 6 `0xC563`; slot 0 `WAH_ONBY`, slot 18
  `AMP_ONBY`, **slot 25 `CAB_TYPE`**, slot 103 `LFO2_WAVE` (duplicate of 102).
- Same ordinal in v12 (`0xC3DF`) and v14 (`0xD2FE`); the block is embedded in a
  generated C-source preset template, so "live UI index" is an inference.
- **40 built-in presets** of **987 bytes** at bank 0 `0x2CE7` (v12/v14
  `0x2B67`): `name[10] + 00 00 + u16 tag + 147×{u8 type, u8 id, u32 BE value} +
  91-byte fast-table block`, `RECTO … JUMP PNL`.
- Bank 11 `0x35E8` is 100 × BE32 linear addresses (stride `0xD19`), not name or
  record pointers. Bank 6 `0xC345` (36 × 5 bytes) remains unresolved.

### 3.4 MIDI / preset dispatch

- **31 cases** at bank 7 **`0x698D`**, entries `<handler_hi, handler_lo, case>`,
  walked by `?C?CCASE` (`0x17F9`); default `0x6A99`.
- `0x2D` → `0x6A5D` → **`B80C`** (RECEIVE_PRESET_PARAMETERS).
- `0x39` → `0x6A62` → **`8BCD`** (MOVE_PRESET).
- `0x3A` → `0x6A67` → **`ABD2`**.
- `0x73` → `0x6A3A` → `A328`; `0x74` → `0x6A3F` → `EA25` (4/12 mode selector).
- `0x7A` → `0x6A44` → **`9192`** — a real updater block handler (32-bit address
  checked against `0x0E00`/`0x0F00`), not an "unsupported" stub.
- This replaced an earlier 25-entry table parsed at `0x699E` with reversed
  field order; every handler was paired with the previous id.

### 3.5 Cabinet tables

- **28 names** at bank 4 `0x478E` (big-endian pointers to 8-char labels).
- **27 little-endian cab IDs** at bank 7 `0x51A0` (`570–585`, `607–626`);
  `JUMBO AC` has no id.
- IDs identical in v12/v14; RP1000 V12 has **26** model names (adds
  `JBL 2X15`) and IDs `570–585`/`608–627`; `DREAD AC` has no id there. RP355
  has no cab list.
- The raw "pointer leads" into these tables were **coincidental bytes**; no code
  loads `0x478E`/`0x51A0` as a constant DPTR. The access path is a computed
  base in a data-driven interpreter.

### 3.6 Non-volatile storage

- **U26 = SST29AL016J70TFI02, 2 MB.** No serial EEPROM, no SPI flash, no
  battery RAM.
- The update image is **1 MB**; the other **1 MB is outside the update map**.
- The application carries a full SST driver, byte-identical in banks 14/15:
  erase `0xA298` (`AA→AAAA, 55→5555, 80→AAAA, AA, 55, 30→SA`), program `0xA34A`
  (`AA,55,A0,data`), read `0xA3C2`.
- Zero static callers; reached through runtime service pointers. Not
  updater-only.
- Ten 2048-byte IRs = 20,480 B fit in **one 64 KB sector** (32 slots), leaving
  **45,056 B**. The `0xFF` runs inside the 1 MB image are not usable.

---

## 4. The GSP1101 user-cab feature

### 4.1 Parameter model and selection

- 176 indexed parameters at bank 8 `0xE8EC`; **`CAB_TYPE` = index 22**,
  parameter number `0x1667`.
- Value array at XRAM **`0x2D7E`**; cell `0x2D94`. Setter bank 9 `0xDFE5`
  (`-0x1651`, reject `≥0xB0`, store at `0x2D7E+index`).
- **Setting CAB_TYPE does not start the stream.** There is no `index == 22`
  special case; the only `B4 16` is data.
- The `cab < 25` test at bank 0 `0xCF6D` indicates the value is the **0..27 name
  index**, not the `570..626` DSP id (strong inference).
- Display tables: 22 short factory labels at `0x6FED`, 22 long at `0x7035`,
  32 (`USER 1..10` + long) at `0x7021`; the menu uses the first two.

### 4.2 The block pump

- **64-byte ring** at XRAM `0x1483`: index `0x14C5 & 0x3F`, count `0x14C3`,
  done flag `0x14C8`.
- Drain: bank 15 `0xD7D9` (bank 14 `0xDE32`) copies to
  `0x2603 + 3 + 0x2704`; the stream ISR bank 0 `0x2F1A` writes to `0xD070` and
  terminates with `0xF5`.
- The producer is the enqueue primitive bank 15 `0xC435` / bank 14 `0xCE62`
  (`base == 0x1483` branch), called by the DSP packet builder/setup, not by the
  parameter writer.
- The `0x1480/0x1482/0x1484 + 5·R3` accesses are **code-space** `MOVC` reads of
  an unrelated 5-byte table, not the XRAM ring.

### 4.3 The `0x7A`/`0x73` receiver (found)

The earlier "no receiver" negative was a search artefact: the command byte is a
C51 `switch` variable, never an immediate.

- Switch table at bank 3 **`0xEC05`**, 31 cases, default `0xED28`.
- **`0x7A`** → `0xEC96` → `0xF859`: `<addr32 BE><len16 BE><data>`, address bytes
  to XRAM `0x147F..0x1482`, reject space `≥0x0F`; space 5 = user data; writes to
  space `0xE5` at `addr[15:0]` with read-back.
- **`0x73`** → `0xED02` → `0x07E5` → bank 0 `0xDD2C` (sub-opcodes
  2/5/0x10/0x30) → `0xDE60` (expects `0x01`, cabIdx→R7, flag→R5) → bank 10
  `0x9D8D` (`0x7E` ACK + store/copy).
- Store primitive: runtime service pointers (XRAM `0x3276` write / `0x3263`
  read / `0x3265` refresh), landing on bank 2 `0xF0B2`/`0xF12A`/`0xF000` — a
  memory-mapped controller window, not flash IAP/SPI.

### 4.4 The playback link is still missing

- Only three sites build `0x2603 + 3 + offset`.
- **0 of 82** storage-service call sites lie in a function touching
  `0x2603`/`0x2704`/`0x2705`/`0x1483`/`0x14C3`/`0x14C5`.
- So the upload/store half is mapped; "select a user cab → read it back →
  stream it" is **not demonstrated**.

---

## 5. Cross-product

- **RP500 vs GSP parameter names:** **86 shared / 17 RP500-only / 90 GSP-only**.
  The 17 RP500-only are the `LFO1/2` and `TREDAL1/VSW_TREDAL1`
  min/max/param/pos block; the GSP expresses those as 48 `ASSIGNLINK_*`.
- `CAB_TYPE` is the only cabinet parameter on either side (RP500 index 25, GSP
  22). Neither has a per-cab EQ.
- RP500/RP1000 share 43.6 % of function bodies; the cab list differs by one
  model (`JBL 2X15`) and the ID alignment.
- The GSP's user-cab feature reused generic plumbing (C48 already has the block
  pump); it added labels and storage, not a new DSP primitive.

---

## 6. The port verdict

**Solved or mapped:**

1. Cab/UI tables and the `CAB_TYPE` model.
2. Transport and storage: 1 MB spare on a 2 MB SST part, with an in-app driver.
3. The GSP receiver and its commit/store path.
4. The RP500 stream source, its two start sites, and a **two-byte** way to
   change the source base.

**Not solved:** whether the DSP accepts a variable-length block and convolves.
That is the gate.

**What the gate needs:** a bench experiment (DSPGATE-1) or a bus capture. There
is no DSP microcode in any artifact, so a simulator cannot answer it.

---

## 7. Corrections made (recorded, not hidden)

- GSP bank bodies start at `k·0x10008` (not `+8`).
- Far-call: **16 dispatchers / 508 thunks**, not 15 / 95; the 95 are the
  bank-15 subset.
- Bank-15 DSP-access table had **stale-DPTR** artefacts: `9D44` reads `D05A`
  only; `B8E8`'s `E800` is a read → 7 command-port writers, not 8.
- `0xD8AD` is a **DSP-mailbox command emitter**, not the preset store.
- The cab-table "pointer leads" were **coincidental bytes**.
- The GSP `0x1483` copy is **indexed**, and the 5-byte table is code space.
- The RP500 dispatch table is at **`0x698D` / 31 cases**; the earlier `0x699E` /
  25-entry parse paired handlers with the wrong ids. `0x7A` is a real updater
  handler; `0x73` is updater control and `0x74` is the mode selector.
- The RP500 store is **2 MB SST**, not "not in flash / serial EEPROM"; the
  earlier answer was true only of the 1 MB code region.
- The uCsim "DSP" is an **unconditional ACK**; the 118,650-byte capture proves
  only that the host has no length cap.
- The S3b brick came from **truncating** a DSP-owned handshake, not from the DSP
  refusing data.

---

## 8. Open questions

1. **The DSP gate** (the only port blocker): does `72-1002` accept a
   variable-length block and convolve?
2. The exact preset-store range/record size; the indirect call edge from the
   preset service to the SST driver; which P1 bit drives `A19`.
3. The GSP playback read-back (store → `0x1483`/`0x2603`).
4. The DSP microcode/ISA and the CPLD/bus topology.
5. The meaning of descriptor byte 0 (`0xC9`), and the RP500's own protocol number
   for `CAB_TYPE` (the GSP's is `0x1667`).

---

## 9. Where everything lives

| Area | Document |
|---|---|
| Master handoff | `00_master/ALL_WE_KNOW.md`, `00_master/PROJECT_STATE.md` |
| Roadmap / state | `00_master/ROADMAP.md`, `00_master/README_FIRST.md` |
| Far-call API | `06_deliverable/rp500_far_call_api.md` |
| DSP driver / stream | `06_deliverable/rp500_dsp_driver.md` |
| Cab tables / IDs | `06_deliverable/rp500_cab_tables.md` |
| Preset dispatch | `06_deliverable/rp500_preset_dispatch.md` |
| Preset protocol | `06_deliverable/rp500_preset_protocol.md` |
| Storage | `06_deliverable/rp500_storage.md` |
| Port hooks / DSPGATE-1 | `06_deliverable/rp500_port_hooks.md` |
| GSP user-cab path | `06_deliverable/gsp1101_user_cab_path.md` |
| GSP cab tables | `06_deliverable/gsp1101_cab_tables.md` |
| GSP parameter model | `06_deliverable/gsp1101_parameter_model.md` |
| Feasibility | `06_deliverable/gsp1101_to_rp500_feasibility.md` |
| Findings index | `06_deliverable/FINDINGS.md` |

**Key evidence notes:** `2026-12-01_rp500_param_index.md`,
`2026-12-01_rp500_presets.md`, `2026-12-01_param_diff.md`,
`2026-12-01_rp500_dispatch_correction.md`, `2026-12-01_gsp_receiver.md`,
`2026-12-01_rp500_flash.md`, `2026-12-01_gsp_block_pump.md`,
`2026-12-01_gsp_cab_trigger.md`, `agent_desc_report.md`,
`agent_dspgate_report.md`, `agent_dspgate_patch.md`.

---

## 10. Reproduce

```powershell
python 04_analysis_scripts\audit_claims.py       # 166/166
python verify_all.py                             # 253/253
python 04_analysis_scripts\prove_claims.py       # 12/12

python 04_analysis_scripts\far_call_targets.py --inventory 05_evidence\2026-12-01_rp500_inventory.tsv
python 04_analysis_scripts\gsp_block_pump.py
python 04_analysis_scripts\agent_dspgate_probe.py --runs 3000
```

---

## 11. The one next step

Run **DSPGATE-1** on the unit, in order: V0 null (must match stock), V2 512
zeros, V3 `+0xF5`, V4 impulse, V5 2048. A proven external reflash path is a
hard precondition. "Audio unchanged" is not a negative. If a capture is
affordable, do it first: count the `0xD070` writes between `0xC1` and `0xC0` on
stock — 24 means a fixed descriptor exchange, more means the DSP reads code
space on demand.
