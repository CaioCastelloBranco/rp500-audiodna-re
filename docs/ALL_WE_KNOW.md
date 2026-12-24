# ALL WE KNOW — handoff for the “reverse all the code” project

**Created:** 2026-12-01
**Source archive:** `D:\OPENCODE\RP500` (full history, private)
**New worktree:** `reverse-all` (this directory)
**Status:** the host side is recovered and buildable; the DSP convolution gate is
unmeasured. **“Not demonstrated” is the finding; “impossible” is not.**

This document is the single entry point for the next phase: a complete
reverse-engineering of the RP500 / GSP1101 code and the surrounding tools.
Everything below is either measured, quoted from a datasheet/BOM, or explicitly
marked as an inference.

---

## 0. The new project

**Goal:** reverse **all** the code, not just the IR path.

That means, for every image in the corpus:

1. Full disassembly and a function-level map (Ghidra + the in-house 8051
   disassembler).
2. Named subsystems: boot, DSP driver, preset/bulk protocol, UI/menu, storage,
   USB/MIDI, cab engine.
3. Recovered data structures: preset records, cab tables, parameter
   descriptors, the 113-byte DSP init block, the 24-byte descriptor.
4. Cross-product diffs (RP500 vs RP1000 vs RP355 vs GSP1101) to separate
   **platform** code from **product** code.
5. The protocols: `.DigBin`, the MIDI/SysEx update protocol, the user-cab wire
   format, and the GSP1101 editor protocol (cross-checked against OpenGSP).
6. If possible, the DSP side: microcode location/format, host-port semantics,
   and a bus model.

**Non-goals / constraints:** no destructive hardware experiments in this phase;
no overclaiming; vendor firmware and vendor binaries stay private; every claim
gets a reproducing script.

---

## 1. The corpus

### 1.1 Firmware images

| Image | Size | Format | Notes |
|---|---|---|---|
| `rp500_v20.bin` | 1,048,576 | flat, 16 × 64 KB banks | RP500 2.0; SHA-256 `718fda7de9206838d5e4945d7cff0c890c3573dc68c81142df23f7dab765fa11` |
| `rp500_v12/v14.bin` | 1,048,576 | flat | earlier RP500 builds |
| `rp500V20.DigBin` | 1,048,708 | container | `>II` records `(address, length)` + payload |
| `gsp1101_v11…vC20.bin` | 1,048,576 | flat | oldest → newest GSP1101 flat images |
| `c48_fw.bin`, `c63_fw.bin` | 1,048,704 | interleaved | 16 × (8-byte descriptor + 64 KB body); use `payload16()` |
| `gsp1101_fw.bin` | 1,062,912 | embedded | C63 image inside the updater `.data` |
| `rp1000V10/V11/V12.bin` | 1,048,688 | flat | sibling platform |
| `rp355V11/V13/V14.bin` | 720,968 | flat, 11 banks | sibling platform |

**C48/C63 extraction:** `payload16(img) = join(img[k*0x10008 : k*0x10008+0x10000] for k in range(16))`.
(The 8-byte descriptor follows each body; an earlier note used `+8` and was 8
bytes off — see §4.2 and `check_gsp_layout.py`.)
All bank-body offsets in the analysis assume this extraction.

**Container:** `.DigBin` is `>II` records of `(address, length)` plus a payload,
covering 16 × 64 KB = 1 MB. A flat 1 MB image round-trips byte-identically.

### 1.2 Updaters / vendor tools

- `Digitech.RP.Series.Firmware.Updater.exe` (RP500; 2.1 and 2.2 builds exist).
- `JUpdater Gsp1101vC63.exe`, `JUpdater GSP1101vC48.exe`,
  `JUserCabUpdater vC59.exe`, `GSPUpdaterV20.exe`.
- Reconstructed updater source: `07_open_source_tools/netupdaterclone_src/`.
- X-Edit GSP1101 (vC46 → vC63) and the `Hmg.Devices.dll` /
  `Hmg.Device.Params.dll` parameter model (see OpenGSP below).

### 1.3 Documentation / service material

- GSP1101 release notes C25, C36, C54, C63 (C54 = first user cabs).
- GSP1101 owner's manual, signal-flow PDF.
- RP500 owner's manual.
- **GSP1101 parts list** (`03_docs/GSP1101 parts list.docx`, 08/31/2007).
- GNX 2 service manual, GSP 2112 schematics, GSP 2101 schematics, RP50
  schematic (added 2026-11-12).

---

## 2. Hardware

### 2.1 RP500 (board `80-0145-A`, component side)

| Ref | Part | Role |
|---|---|---|
| **U25** | **AudioDNA2 `72-1002 GREEN`**, 144-pin LQFP | main DSP/CPU, external bus |
| U24 | Samsung `K4S641632N-LC75`, 64 Mbit | DSP SDRAM |
| **U26** | **`SST29AL016J70TFI02`**, 16 Mbit = 2 MB, TSOP-48, 3.3 V | firmware flash (firmware is the first 1 MB) |
| U19 | TAS1020B | USB audio/MIDI controller (own ROM bootloader + I²C EEPROM) |
| U10–U13 | 74HCT574 | address/bank latches |
| U29 | PA04A (8-pin) | small EEPROM / supervisor (not yet fully identified) |

### 2.2 GSP1101 (from the parts list)

| Qty | Part | Description |
|---|---|---|
| **2** | **`72-1002`** | **IC Audio DNA2 Rev B ASIC, 144-pin LQFP** |
| 2 | `72-0099` | 64 Mbit SDRAM (one per DSP) |
| 1 | `72-0089-06V1` | 16 Mbit 3.3 V flash, “GSP1101 OS” |
| 1 | `72-0071` | TAS1020B USB controller |
| 1 | `72-0175-00V1` | **CPLD EPM3032A TQFP44** (likely address decode / chip select) |
| 1 | `72-0157` | CS42426 codec, 2 in / 6 out |
| 1 | `72-0240` | AK4556 codec, 24-bit 192 kHz |
| 1 | `72-6318` | SRAM AS7C3256 32K × 8 |
| 3 | `72-0020` | 74LCX244 buffer |
| 3 | `72-1263` | 74HC574 octal D flip-flop |
| 2 | `72-1452` | 74AC138 1-of-8 decoder |
| 1 | `72-5437` | 74HC273 octal D flip-flop |

**The two-chip question is settled:** the GSP1101’s two DSPs are **2 ×
`72-1002` Rev B**, the **same base part** as the RP500’s single U25
(`72-1002 GREEN`). There is no GSP-only AudioDNA2 variant, and the two GSP
chips are the same revision as each other. The second chip is capacity, not a
different instruction set.

### 2.3 Sibling lineage (from the service BOMs)

| Product | DSP part | Qty | Generation |
|---|---|---|---|
| GSP 2101 (1993) | `72-3172` | 1 | DigiTech custom DSP (pre-AudioDNA) |
| GSP 2112 (1998) | `72-3042` TMS57070 + `72-3181` SDISC3181 | 1 + 2 | pre-AudioDNA |
| GNX 2 | `72-5433` | **3** | AudioDNA (Atmel QFP-144) |
| RP50 | `72-5433` | 1 | AudioDNA |
| **GSP1101** | **`72-1002`** | **2** | **AudioDNA2 Rev B** |
| **RP500** | **`72-1002`** | **1** | **AudioDNA2** |

The DSP count is a product-tier choice, not a feature flag.

---

## 3. The 8051 platform

- 8051 core with **banked code**: 16 × 64 KB banks. Bank switching is done via
  the P1 low nibble / external latches.
- **XDATA** (64 KB): roughly
  - `0x0000–0x3FFF` — XRAM variables / buffers;
  - `0xD000–0xEFFF` — DSP host window;
  - `0xF000+` — scratch / buffers.
- Code is read with `MOVC A,@A+DPTR`; XDATA with `MOVX`.
- Bank 14 and bank 15 contain the DSP driver (the two code-space stream sites
  live there).
- `verify_all.py` (253 checks) and `audit_claims.py` (138 checks) re-derive the
  load-bearing facts from the images.

---

## 4. The DSP host interface

Common to RP500 and GSP1101:

| Address | Role |
|---|---|
| `0xD070` | DSP **data** port (byte stream / register write; **read back** as the per-byte accept bit in the bank-15 stream) |
| `0xD06E` | DSP **status** (flow control) |
| `0xE000` | DSP **command** port |
| `0xE200` | control/command register (values 1, 2, 4, 8, 0x10) |
| `0xE400` | select/strobe (RP500: 0; GSP: 1, 0x40, 0x80) |
| `0xE600` | RP500 mailbox/control (GSP does not use it) |
| `0xE800` | GSP codec/control sequence (0xA0…0xC0) |
| `0xD000–0xD0FF` | DSP register file |

- A **113-byte configuration block** (`0x2C80` bank 14 / `0x2CBB` bank 15,
  identical in both) is copied byte-wise into DSP registers `0xD000–0xD070`,
  skipping `0xD059`. Its last byte lands on `0xD070`.
- `0xD070` is therefore written by at least two mechanisms: the sequential
  descriptor stream and the byte-wise register copy.

### 4.1 RP500: the 24-byte descriptor

- Two code-space stream sites:
  - bank 14 `0x9AB6` → source `0x2DC2 + n`, commands `0xC0` (ready) / `0xC1` (start);
  - bank 15 `0xBEA8` → source `0x2E3B + n`, command derived from the `0xFDFC`
    latch (`| 1` start at `0xBE19`, `& ~1` stop at `0xBDF3`), which resolves to
    `0xC1` / `0xC0`. The older "command `0xA0`" line was wrong — see C10 in
    `05_evidence/claims_ledger.md`.
- The first **24 bytes** are byte-for-byte identical in both banks:
  `c9 12 12 34 12 10 00 09 01 01 0c 50 0a 20 01 00 12 ab 02 0a ed 02 00 1f`.
- The block is immediately followed by executable code (`E6` = `MOV A,@R0`).
- Byte counter: XRAM `0xFF24`/`0xFF25`; `DPTR = base + counter`.
- **No length limit in the host code.** The `0x7FF8` compare is a **stall
  abort** on the “status did not change” path, not a byte cap. Measured under
  uCsim: 118,650 bytes pushed with an always-acknowledging DSP, still going.
  **Caveat (2026-12-01):** the uCsim “DSP” is three expressions that
  acknowledge every write; this proves the **host** has no cap, not that a DSP
  accepts more than 24 bytes (`agent_dspgate_report.md`).
- **Conclusion:** it is a cabinet-independent **DSP parameter descriptor**, not
  an IR table. Factory cabinets are **parametric DSP models**; there are no
  factory IRs anywhere in the family.

### 4.2 GSP1101: the variable-length stream

- 2 code-space sites + **32 XRAM store sites**.
- The 32 are **2 interrupt handlers × 16 code banks**, not 32 streams and not
  two chips. Both handlers read the same source and write the same `0xD070`.
- C48: source `0x2445 + index`, index XRAM `0x233F`, length `0x2546`.
- C63: source `0x2603 + index`, index XRAM `0x24FD`, length `0x2704`.
- Terminator: `0xF5` written to `0xD070`.
- IR staging: XRAM `0x1483+` → XRAM `0x2603+`, count in XRAM `0x14C3`
  (C63 bank 15 `0xD7D1`).
- The **oldest build (v11)** already has the identical transport, with the
  cells merely moved: length `0x2164`, index `0x1F5D`, command `0x2B4F`,
  source `0x2063 + index`. **The transport predates the user-cab feature.**

> **Coordinate note (2026-12-01).** The instruction addresses in this subsection
> were quoted against an extraction shifted 8 bytes into each GSP bank body.
> The bodies actually start at `k·0x10008`, so **add 8 to every instruction
> address here** (e.g. the C63 source build is at `0x2F46`, not `0x2F3E`).
> Encoded CPU values — source bases and XRAM cells like `0x2603` — are unchanged.
> Proof: `04_analysis_scripts/check_gsp_layout.py`. Several older scripts
> (`compare_blocks_final.py`, `prove_claims.py`, `audit_claims.py`) still use the
> `+8` extraction, so their GSP addresses are 8 low for the same reason; their
> *values* remain valid.

### 4.3 Two-chip test (2026-11-12)

- `0xFDFC` is **RP500-only** (49 refs; **0** in every GSP build v11→C63). The
  old “GSP selects its second chip via `0xFDFC`” claim is **wrong**.
- The IR path touches only `0xD070` and the `0xE000` flow-control byte
  (`|0x80`, `|0x40`); no `0xE200`/`0xE400`.
- The only GSP-only two-select access is `0xE400` ← `0x40`/`0x80` + read
  `0xEC40` — a status/ID path, not the IR path.
- The parts list closes the chip-identity question (2 × `72-1002`).

### 4.4 The handshake at bit level (verified 2026-12-01, bank 15)

Phase 1 disassembly refines the one-line "`0xD06E` status" description above.
The bank-15 stream is a **three-bit state machine across two registers**, and
`0xD070` is used bidirectionally in this path:

| Bit | Register | Meaning | Where |
|---|---|---|---|
| 2 | `0xD06E` | change strobe (sample differs from the last) | `0xBE2B 65 2F` / `0xBE2D 20 E2` |
| 3 | `0xD06E` | a byte is available | `0xBE52 E5 2F` / `0xBE54 30 E3` |
| 0 | `0xD070` | per-byte accept (read back) | `0xBE57 90 D0 70 E0 54 01` |

- **Arm**: entry `0xBDE7` falls through into `0xBE00`. It moves the IRAM pointer
  at `0x38` back two slots and zeroes the two bytes it points at (the stall
  watchdog), clears `0xFDFC` bit 0 and writes that byte to `0xE000`; then it
  sets `0xFDFC` bit 0, echoes it to `0xE000` and seeds the stream index (XRAM
  `0xFF24`/`0xFF25`) to `0xFFFF`, so the first increment wraps to 0.
- **Wait** (`0xBE24`): samples `0xD06E`. A change in bit 2 enters the send path;
  bit 3 set means a byte is available; the host reads `0xD070` and advances
  only when bit 0 is 1.
- **Pump** (`0xBE97` → `0xBEA8`): `DPTR = 0x2E3B + index`, `MOVC`, then
  `MOVX @0xD070`, and back to `0xBE24`. The 16-bit index wraps at `0xFFFF`.
- **Stall abort**: if the status does not change, the 16-bit stall watchdog at
  the IRAM pointer `0x38` is compared against `0x7FF8` and the routine returns
  via `0xBEB0`. This is §4.1's C2 finding, unchanged.
- **The other `0xD070` mechanism**: the 113-byte register copier is entered at
  `0xB86A` (reset at `0xB864`). Bound `0x71`, index `0x59` skipped, source
  `0x2CBB`, destination `0xD000 + index`. Its `DPTR` is computed, so a
  constant-`DPTR` scan does not see it — that is why it was missed at first.

This does not move any conclusion in §7; it makes the handshake explicit and
testable (`audit_claims.py` §12b; `prove_claims.py` C9).

### 4.5 The GSP's two streams (2026-12-01)

The GSP carries **both** the RP500-style descriptor stream and the user-cab
stream, next to each other in XRAM:

| | Descriptor stream | User-cab stream |
|---|---|---|
| handler | bank 15 `0xD53C` | bank 0 `0x2F1A` (every bank) |
| source | code `MOVC 0x3666 + counter` | XRAM `0x2603 + 3 + index` |
| counter/index | 16-bit `0x2601/0x2602` | 8-bit `0x24FD` |
| length | none | `0x2704` |
| terminator | none | `0xF5` |
| trigger | polls `0xD06E`, `0x7FF8` stall abort | interrupt, flag IRAM `0x19` |

Staging: user bytes at XRAM `0x1483` (count `0x14C3`) are copied into `0x2603`
at bank 15 `0xD7F7`. Both v11 and C63 have **34 `0xD070` stores and 34
terminators**. The descriptor path is the same shape as the RP500's; the port
must add the second, XRAM-sourced stream (staging, index/length, terminator,
consumer). See `06_deliverable/gsp1101_user_cab_path.md`.

---

## 5. The GSP1101 user-cab format

### 5.1 The 2048-byte record

| Offset | Size | Content |
|---|---|---|
| `0x000` | 4 | `00 5C 00 05` header |
| `0x004` | 8 | `00 05`, slot, `00 00 00 08 00` |
| `0x00C` | 4 | sample count, BE32 (`0x80` = 128) |
| `0x010` | 512 | **128 × signed 32-bit big-endian coefficients** |
| `0x7E7` | 23 | filename, NUL-padded |
| tail | 2 | slot, flag (audition/store) |

- **Mono:** the downloader takes the first 128 samples of the left channel and
  applies the same IR to both outputs.
- User cabs do **not** appear on the XLR outputs unless the option is enabled.
- 10 slots × `0x800` at `0x50000` (GSP layout).
- `usercab_encode.py` reproduces the record byte-for-byte (`--selftest` green).

### 5.2 The wire protocol

- Handshake, `0x7A` chunked writes, `0x73` commit, Super7 packing, XOR/`0x7F`
  checksum.
- Upload is aimed at the **currently selected slot**.
- The commit flag is the **audition/store** bit (audition = RAM, no reboot;
  store = flash + reboot).

---

## 6. Prior art: OpenGSP (client-side GSP1101 editor)

**URL:** https://opengsp.dev/
**Owner’s notes (2026-12-01):** it runs **entirely on the client side** — there
is no server API; the protocol and the parameter model are in the JS bundle.
It does **not load IRs yet** (user-cab support is not shipped); the bundle’s
user-cab plumbing is **protocol evidence**, not a working feature.

- The bundle is `./assets/index-BuXGPl8t.js` (≈652 KB, minified).
- It is a Web MIDI (SysEx) editor for the DigiTech GSP1101, with WAV → user-cab
  import.

### 6.1 Message IDs extracted from the bundle

| ID | Name |
|---|---|
| 17 | `RxGlobalParams` |
| 24 / 25 / 27 | `ReqBulkDump` / `RxBulkStart` / `RxBulkEnd` |
| 32 | `RxUserPresetIndexTable` |
| 33 / 34 | `ReqBankPresetNames` / `RxBankPresetNames` |
| 40 / 41 | `ReqPresetName` / `RxPresetName` |
| 42 / 43 / 44 / 45 | `ReqPreset` / `RxPresetStart` / `RxPresetEnd` / `RxPresetParams` |
| 56 | `LoadPreset` |
| 86 / 87 | `ReadObject` / `DeleteObject` |
| 90 / 91 | `ReqTable` / `RxTable` |
| 112 | `RxChangeNotify` |
| **115** | **`UserCabApply`** |
| **122** | **`UserCabWrite`** |
| 126 / 127 | `Ack` / `Nack` |

### 6.2 User-cab message plumbing present in the bundle (not a shipped feature)

> **Owner’s statement (2026-12-01): the app does not load IRs yet.** The
> messages below are the format the code would use; they are evidence of the
> device protocol, not proof that OpenGSP can upload a cab today.

- 256-byte chunks (`UserCabWrite`, msg 122) with `(address, 1, 0, …256 bytes)`.
- `UserCabApply` (msg 115) payload is `[…, slot-1, mode]`, with
  `mode = {read:0, live:1, flash:2}`; the frame is `73 30 01 slot mode`.
- 10 slots, 2048-byte cab area per slot.
- WAV import supports level (dB) and mono-left.

### 6.3 The parameter model

The bundle embeds a **large preset-parameter table** whose own source is
`Hmg.Devices.dll / Hmg.Device.Params.dll` from **X-Edit GSP1101 Beta vC63**,
dumped via reflection. It includes parameter IDs, `idName`, display names,
converters and ranges (e.g. `MidiChannel_1` id 12294, `MidiCcRcvType_1` id
12800). This is the best available external map of the GSP1101 parameter space
and a direct cross-check for the firmware’s parameter tables.

**Caveat:** OpenGSP is third-party software. Use it as **protocol/parameter
evidence**; check its licence before copying code or data wholesale. It does
**not load IRs yet** (owner, 2026-12-01), so the user-cab code is a future
feature, not a reference implementation you can rely on.

---

## 7. What is established (closed questions)

1. **The RP500’s DSP payload is a 24-byte parameter descriptor**, identical in
   both cabinet banks and followed by code — not an IR, not a coefficient block.
2. **There are no factory IRs** in the RP500, GSP C48/C63 or V20. The factory
   cabinets are parametric DSP models.
3. **The GSP1101’s user IR rides a separate variable-length XRAM stream** that
   the RP500 firmware does not have. The port must **add** that path.
4. **The transport predates the feature** (v11 already has it); C48/C63 added
   the host-side feature, not the DSP primitive.
5. **C48 → C63 changed nothing in the DSP init/transport**; the IR build is a
   full rebuild with the same host interface.
6. **The GSP’s 32 XRAM sites are 2 handlers × 16 code banks**, not two chips.
7. **The GSP’s two DSPs are the same `72-1002` part as the RP500’s one DSP.**
   No chip-variant explanation survives.
8. **`0xFDFC` is RP500-only**, not a GSP chip-select.
9. **The GSP’s only two-select access** is `0xE400` ← `0x40`/`0x80` + read
   `0xEC40` (status/ID), not the IR path.
10. **The RP500 firmware update works end to end on hardware**, and the unit
    was recovered after a failed experiment by external U26 programming.
11. **The `FFFF:FFFE` DFU is the TAS1020B’s ROM bootloader**, targeting its own
    I²C EEPROM — not the firmware flash U26.
12. **Every product in the corpus is Keil C51** (not SDCC): runtime at RP500
    `0x0F9E`, RP1000 `0x0F7C`, RP355 `0x100E`, GSP C63 `0x1238`; ~65 routines per
    bank, replicated. The C51 runtime accounts for 1,118 named RP500 functions
    (`2026-12-01_keil_c51.md`).
13. **Only RP500 and RP1000 share a codebase.** 43.6 % of their distinct bodies are
    byte-identical (21 % of bytes), and 95.7 % of those sit at the same address.
    Banks **8–13 are shared platform**; banks 0–7 and 14–15 are product,
    including the DSP driver banks (`2026-12-01_cross_product.md`).
14. **RP355 and the GSP1101 are separate codebases.** Each shares only the C51
    runtime with RP500/RP1000 (~2–3 %). **GSP v11 → C63 is also a full rebuild**
    (2.9 % shared), so GSP revisions cannot be diffed byte-wise; the transport
    matches only structurally (34 stores, 34 terminators, moved cells).
15. **The RP500 core is 8052-class**: serial, timer 1, timer 2 and an additional
    interrupt source are enabled (`IE=0x38`/`0x14`, `SETB ET2`, bit `0xAE`).
16. **The GSP bank bodies start at `k·0x10008`, not `k·0x10008+8`.** GSP
    instruction addresses quoted in this document's earlier sections are 8 bytes
    low; encoded CPU values (bases, cells) are unaffected. Proof:
    `check_gsp_layout.py`.
17. **The platform has a 16-dispatcher far-call surface; bank 15 is the service
    bank.** Bank 0 holds 16 dispatchers at `0x027C + 0x13·k` (`k=0..15`), each
    ending `LJMP 0x0200+8k`, where that stub is `MOV P1,#F0h|k ; RET`. Every bank
    carries 508 thunks (`MOV DPTR,#target ; LJMP <dispatcher>`), 8,128 in total
    across 13 target banks. The **95** targets reached through `0x0399` (stub
    `0x0278`, `MOV P1,#FFh`) run in **bank 15** and are the service-bank API; 52
    were missing from the bank-15 map, and seeding them recovers them.
    (`rp500_far_call_api.md`, `far_call_targets.py`)
18. **The GSP's cab lists are three pointer tables**: 44 internal names (bank 11
    `0xEC25`), 22 factory display names (bank 5 `0x6FED`), and 32 display entries
    (bank 5 `0x7021`) with `USER 1..10` prepended. Ten user slots share one index
    space across UI, storage and DSP selection. (`gsp1101_cab_tables.md`)
19. **There are no per-cab EQ parameters.** The parameter model (176 indexed parameters,
    bank 8 `0xD800`–`0xEA00`) has exactly two cab entries — `CAB_TYPE` and
    `CAB_EN_XLR_LPF` — and a separate 10-parameter `EQ_*` block plus `AMPEQ_*`.
    Cab voicing is inside the DSP, selected by index.
    (`gsp1101_parameter_model.md`)
20. **The RP500's DSP initialisation is fixed and start-up only.** Two blobs are
    sent once: a 113-byte register image (bank 15 `0x2CBB` → `0xD000+i`, hole at
    `0x59`) and a 24-byte descriptor (bank 15 `0x2E3B` → `0xD070`). Each occurs
    exactly twice in the image (the bank-14/15 driver copies). `CAB_TYPE` is
    parameter index **25** of the 104-entry name array at bank 6 `0xC563`; its
    value is sent later as an ordinary parameter and cannot index these tables.
    There is no per-cab descriptor selection. (`rp500_dsp_driver.md` §4.1,
    `agent_desc_report.md`)
21. **The GSP's user-cab receiver is located.** The command byte is a C51
    `switch` variable, not an immediate; the table is bank 3 `0xEC05` (31 cases,
    `<handler_hi,handler_lo,case>`). `0x7A` → `0xF859` parses
    `<addr32 BE><len16 BE><data>` and writes to the space selected by address
    byte 1 (space 5 = user data, target space `0xE5`), with read-back.
    `0x73` → `0x07E5` → bank 0 `0xDD2C` (sub-opcodes 2/5/0x10/0x30) → `0xDE60`
    → bank 10 `0x9D8D` (ACK + store). The playback read-back into
    `0x1483`/`0x2603` is still not demonstrated.
    (`2026-12-01_gsp_receiver.md`)

## 8. What is still open

1. **Does the RP500’s `72-1002` accept a variable-length block and convolve
   with it?** The one real gate. The existing uCsim “DSP” cannot answer it
   (it acknowledges every write). The cheapest test is **DSPGATE-1**: two
   immediate bytes move the stream source to bank 15 `0xE100`, with a null
   build (`N = 0`) verified byte-identical to stock; then 512 zeros, `+0xF5`,
   impulse, 2048. Needs a proven flash-recovery path first
   (`agent_dspgate_report.md`).
2. **The CPLD / bus topology.** Is `0xD070` broadcast to both GSP chips, or
   muxed by the EPM3032A? The schematic/CPLD netlist would settle it.
3. **The DSP microcode/ISA.** Not in any artifact; if it lives in the ASIC’s
   ROM, the part number says it is the same core.
4. **The RP500 user-preset physical store.** It is the **2 MB SST29AL016**
   (U26), not a serial EEPROM: the 1 MB update map leaves 1 MB spare and the
   app carries an SST erase/program/read driver (bank 15 `0xA298`/`0xA34A`/
   `0xA3C2`). Open: the exact preset range and the indirect call edge.
5. **The bootloader’s validation/format.** Static analysis still open.
6. **A complete code map.** This is the new project.

---

## 9. Tools and scripts

| Tool | Purpose |
|---|---|
| `04_analysis_scripts/d51.py` | 8051 disassembler used for all listings |
| `04_analysis_scripts/rp500_ucsim_run.py` | run the real firmware in uCsim |
| `rp500_ucsim_banks.py` / `rp500_ucsim_dsp.py` | bank-switch + DSP-handshake model |
| `rp500_ucsim_stream.py` | capture the actual `0xD070` byte stream |
| `04_analysis_scripts/compare_blocks_final.py` | RP500 vs GSP DSP-block comparison |
| `04_analysis_scripts/compare_gsp_timeline.py` | v11 → C63 timeline comparison |
| `04_analysis_scripts/two_chip_test.py` | 0xD070 site census, `0xFDFC`/`0xE400`/`0xEC40` |
| `04_analysis_scripts/usercab_encode.py` | WAV → 2048-byte record (byte-exact) |
| `04_analysis_scripts/digbin_pack.py` | `.DigBin` pack/unpack/verify |
| `04_analysis_scripts/patch_cab_name.py` / `patch_updater.py` | build/flash experiments |
| `verify_all.py` (253) / `audit_claims.py` (111) | re-derive the claims |
| `04_analysis_scripts/docx_text.py` | parts-list extraction |
| `04_analysis_scripts/pdf_dsp_grep.py` | service-manual keyword scan |
| `04_analysis_scripts/make_reflash_pdf.py` | technician brief PDF generator |
| `07_open_source_tools/netupdaterclone_src/` | reconstructed updater source |
| Ghidra 12.1.4 / REA | GUI disassembly and evidence bundles |

---

## 10. Plan for “reverse all the code”

### Phase 0 — freeze the corpus (1 day)

- Recompute SHA-256 for every image; write a manifest.
- Tag the archive; keep the recovery image and the technician brief.
- Record the exact tool versions (SDCC, Ghidra, Python).

### Phase 1 — disassembly pipeline (2–4 days)

- Import every bank of every image into Ghidra with the 8051 processor.
- Add the in-house `d51` listings as a cross-check.
- Produce a per-bank function table: entry, size, callers, XDATA/DSP refs.
- Identify vectors, bank-switch stubs, and the reset path.

### Phase 2 — subsystem map (1–2 weeks)

Name and document:

1. **Boot / init**: reset, bank switch, DSP init (113-byte block), flash
   self-check.
2. **DSP driver**: `0xD070` stream, `0xD06E` handshake, `0xE000` commands,
   the 24-byte descriptor, the 113-byte register copy.
3. **Preset / bulk protocol**: the gdigi/HMG message IDs, `MOVE_PRESET`
   (`0x39`), the 12-message dispatch table.
4. **UI / menu**: cab list, parameter screens, test mode (`DSP ON`,
   `DSPBYP`, `DSP 3`, `DSP 4`).
5. **Storage**: the exact preset range/record size and the indirect call edge
   to the SST driver (device, driver and 1 MB spare are known).
6. **USB / MIDI**: TAS1020B interface, the MIDI dispatch, SysEx.
7. **Cab engine**: the factory cab table, the parameter descriptors, the
   user-cab path.

### Phase 3 — cross-product diff (1 week)

- Align RP500 / RP1000 / RP355 / GSP1101.
- Mark shared **platform** routines vs product-specific code.
- The coefficient loader is already known to be shared (RP1000 uses the same
  `0x2DC2`/`0x2E3B` bases; only the counter cell differs).

### Phase 4 — data structures (1 week)

- Preset record layout (from the protocol + the firmware tables).
- Cab table entries (24-byte descriptor, the 104-entry parameter table).
- The 113-byte DSP init block, field by field.
- The parameter model cross-checked against OpenGSP’s `Hmg.Device.Params`
  table.

### Phase 5 — protocols (1 week)

- `.DigBin` container (already byte-exact).
- MIDI/SysEx update (handshake, `0x7A`/`0x73`, Super7, checksum).
- User-cab wire format (cross-check with OpenGSP: `UserCabWrite` 122,
  `UserCabApply` 115, 256-byte chunks, `73 30 01 slot mode`).
- GSP1101 editor protocol (OpenGSP message map).

### Phase 6 — DSP side (open-ended)

- Search for a host-loaded microcode image in any firmware.
- If the microcode is in the ASIC ROM, document that the part number is the
  same and the gate is a bench measurement.
- Build a host-port model: commands, registers, stream semantics.

### Phase 7 — documentation + verification

- One page per subsystem, with addresses and reproducing scripts.
- A claims ledger: every claim has a test.
- A final “what is proven / what is inferred / what is open” table.

---

## 11. Rules

1. **Static first.** No destructive hardware experiments in this phase.
2. **No overclaiming.** “Not demonstrated” ≠ “impossible.” Every negative gets
   the same evidence standard as a positive.
3. **Vendor artifacts stay private.** The public repo carries analysis, tools,
   photos and recovery only.
4. **Every claim gets a script.** If it cannot be re-derived, it is a note, not
   a finding.
5. **Keep the recovery path.** The unit is recoverable by external U26
   programming; never depend on the firmware booting.

---

## 12. Credits

From `00_master/CREDITS.md` (SQLite session database, complete history):

| Model | Share |
|---|---|
| **DeepSeek V4.1 Flash** | 38 % — RE phase and a large share of the build phase |
| MiniMax M3.1 Flash | 27 % — packer, cab rename, updater patch, bank map, simulator, docs |
| Nemotron 3.5 Super VL | 10 % — early analysis / REA |
| LongCat 2.5 | 9 % — early analysis / REA |
| Nemotron 3.5 Lightning | 7 % — first pass |
| Crouton Alpha | 4 % — REA bring-up |
| GLM 5.3 Flash | 3 % — first pass |
| Flint 40B | 2 % — analysis / assembly |
| MiMo v2.6 Flash | 1 % — bring-up |

Tools: Ghidra 12.1.4, REA, SDCC 4.5.0 (uCsim), 8051Enthusiast `at51`/
`delsum`/`biodiff`, ILSpy, and the OpenGSP project as protocol prior art.

---

*End of handoff. Start with Phase 0: hash the corpus, then open bank 15 of
`rp500_v20.bin` and the DSP driver at `0xB86A`/`0xBE97`.*
