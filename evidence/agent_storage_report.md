# RP500 storage: where user presets live, and can the app write NVM?

**Question.** The RP500 persists 100 user presets (and would need somewhere to
put 10 x 2048-byte user IRs). Where is the non-volatile store, what can write
it, and is there room?

> **Parent note (2026-12-01).** The dispatch-table section below uses the
> shifted table (`0x699E`, 25 entries, `0x39 -> 0xABD2`). Corrected: the table
> is at `0x698D` with 31 cases, `0x39 -> 0x6A62 -> 0x8BCD`, `0x3A -> 0x6A67 ->
> `0xABD2` (`2026-12-01_rp500_dispatch_correction.md`). The SST driver, device
> and capacity findings are unaffected.

**Short answer.**

* The only non-volatile device on the board is **U26, a `SST29AL016J70TFI02`
  16 Mbit (2 MB) flash**. There is no serial EEPROM, no SPI flash and no
  battery-backed RAM. User presets are therefore in U26.
* The **application firmware contains a complete SST sector-erase /
  word-program / read-back driver** (414 bytes, three entry points, duplicated
  byte-for-byte in banks 14 and 15). It is *not* an updater-only blob: it is
  linked into the same 1 MB image the device runs, and the attached hardware
  log proves the running image programs 1 MB of flash.
* The **exact bytes of the preset region are not demonstrated**. The update
  map is exactly the first 1 MB of a 2 MB part; the remaining 1 MB is the only
  place user data can survive a firmware update, but the P1 spare bit that
  would select it is not resolvable from the image alone.
* **Capacity is not a problem.** 10 x 2048 = 20,480 bytes. One 64 KB sector
  holds 32 such records; even with a 2 KB record header the ten records fit in
  a single sector with ~44 KB to spare.

Everything below is re-derived by
`04_analysis_scripts/agent_storage_scan.py` from the shipped images. Nothing
was flashed.

---

## 1. The device

| Ref | Part | Evidence |
|---|---|---|
| **U26** | **`SST29AL016J70TFI02`** (SST / Cypress), 16 Mbit = **2,097,152 B**, TSOP-48, 3.3 V | part number legible in `05_evidence/board/10_flash_SST29AL016J.jpg`; `05_evidence/board/02_dsp_audioDNA2_sdram_flash.jpg` shows it next to U25 on the same bus |
| U25 | AudioDNA2 `72-1002 GREEN`, 144-LQFP | main CPU + DSP; the 8051 core and the flash bus are inside this part |
| U24 | Samsung `K4S641632N-LC75`, 64 Mbit SDRAM | DSP sample memory — **volatile** |
| U19 | TAS1020B | USB audio/MIDI bridge; its own small I2C EEPROM is on the *USB* side, not reachable as a preset store |
| U29 | 8-pin part near U26 (board note says "PA04A") | not identified; no code path addresses it, so it is not the preset store |

Board photos and the earlier BOM note agree that U26 is the firmware flash.
Note the size mismatch that matters here: **the image is 1 MB but the chip is
2 MB.**

### 1.1 There is no serial store

Three independent checks, all in `agent_storage_scan.py` section 1:

| Check | Result |
|---|---|
| XDATA (MOVX) write map, dead-code filtered | 343 distinct targets; every verified low-XDATA write is either the SST command address (`0xAAAA`, `0x5555`) or the `0x00BA` suspend/resume cell |
| Port-bit toggles (SETB/CLR/CPL/`MOV C,bit` on P0-P3) | busiest 256-byte window = **5** toggles. A bit-banged I2C or SPI transfer needs tens; there is no clock/data pair |
| `MOV P1,#imm` census | only `0xF0..0xFF` (bank latch) — the flash module's `0x40|bank` form is the only other use |

A serial EEPROM/flash driver would show either a repeated `MOVX` block/register
window or a tight port-toggle loop. Neither exists. The low-XDATA "writes" a
naive linear sweep reports (`0x01F9`, `0x7E23`, `0xBA00`, ...) are instruction
fragments inside data tables; the script prints the sites so each can be
checked. They are not code.

---

## 2. The map

### 2.1 What the device itself reports

The updater log (`05_evidence/2026-11-10_rp500_updater_flash.log`) records the
device's own flash map after the `0x7B` request:

```
Flash map: maxBlock=256, segments=16
  segment addr=0x00000000 size=0x00010000
  ...
  segment addr=0x000F0000 size=0x00010000
Data to write: 1048576 bytes across segments
```

and 4,039 `0x7A` data blocks of 256 bytes were accepted. So:

* the **update region is exactly 16 x 64 KB = 1 MB**, addresses
  `0x000000-0x0FFFFF`;
* it matches the 16 8051 code banks (`bank*0x10000 + offset`);
* it does **not** cover the other 1 MB of the 2 MB part.

### 2.2 Address decoding (proven part)

The flash module issues its commands at CPU addresses `0xAAAA` / `0x5555`.
The SST 29AL016 command set uses `0x5555` / `0x2AAA` (the same pair as the
SST x16 siblings, e.g. `SST39VF1601`). The factor of two is the byte lane:
**CPU `A0` selects the byte within the 16-bit word, so flash `A0..A18` = CPU
`A1..A19`** (x16, word mode, `BYTE#` high). That is consistent with the
single-byte `MOVX @DPTR,A` at `0xAAAA`/`0x5555`.

Consequence: one CPU 20-bit address space (1 MB of byte addresses) reaches
512K flash words = **1 MB of the 2 MB part**. The missing word-address bit
(`A19`, the second megabyte) has to come from the bank latch. The flash module
sets `P1 = 0x40 | bank` while normal code uses `P1 = 0xF0 | bank`, so the high
nibble is a set of bus-control bits, not a plain bank field. Which bit is
`A19` is **not demonstrated** without the schematic/CPLD image.

### 2.3 The two candidate user regions

| Candidate | Size | Survives a firmware update? | Evidence |
|---|---|---|---|
| **The megabyte outside the 16-segment update map** (logical `0x100000-0x1FFFFF`) | 1 MB (16 x 64 KB sectors) | **yes** — the update map stops at `0x0FFFFF` | needs the spare P1 bit to drive flash `A19`; which physical half it is depends on that bit's idle level |
| Free `0xFF` runs inside the image | 161,722 B in 32 runs | **no** — the updater writes 548 all-`0xFF` blocks in segments 1-15 (counted in `06_deliverable/rp500_storage.md` from the log + patched image), so every run is rewritten | measured; `05_evidence/agent_storage_retained.tsv` |

The second row is why the earlier note ("no persistent space in the flash") was
written. It is true for the *code* region, but it is not true for the chip: the
2 MB part has 1 MB the updater never touches.

The GSP1101 — same `72-1002` DSP, same updater, same 16 Mbit flash, same 1 MB
OS — is the strongest cross-check. Its release notes say user cabinets are
written "to flash and reboot", and the C63 fix list contains:

> `factory reset (including after an update) doesn't erase your user cabinets`

i.e. on that platform user data lives in flash **outside** the OS image. The
RP500 is the same hardware generation and the same driver.

---

## 3. The read / write / erase primitives

### 3.1 Location

The module is **414 bytes**, placed at a different offset in two banks. The two
copies are **byte-identical** (`cmp` in section 3 of the script):

| Role | Bank 14 (CPU) | Bank 15 (CPU) | Offset in module |
|---|---|---|---|
| sector erase | **`0x8A6A`** | **`0xA298`** | +0x000 |
| word program | **`0x8B1C`** | **`0xA34A`** | +0x0B2 |
| read / copy out | **`0x8B94`** | **`0xA3C2`** | +0x12A |

The same sequence occurs in every product image in the corpus (RP500 v12/v14/v20,
RP500-from-updater, RP1000 v10/v11/v12, RP355 v11/v13/v14, GSP1101 v11/v12/v13/v20/C20/C48/C63),
always twice. It is a platform module, not a product-specific one.

### 3.2 Exact command bytes

Sector erase, bank 15 `0xA2B6` (bank 14 `0x8A88`) — first 36 bytes:

```
90 AA AA 74 AA F0     MOV DPTR,#AAAAh ; MOV A,#AAh ; MOVX @DPTR,A
90 55 55 74 55 F0     MOV DPTR,#5555h ; MOV A,#55h ; MOVX @DPTR,A
90 AA AA 74 80 F0     MOV DPTR,#AAAAh ; MOV A,#80h ; MOVX @DPTR,A
74 AA F0              MOV A,#AAh      ; MOVX @DPTR,A      (DPTR=AAAA)
90 55 55 74 55 F0     MOV DPTR,#5555h ; MOV A,#55h ; MOVX @DPTR,A
74 30                 MOV A,#30h
8C 83 8D 82 F0        MOV DPH,R4 ; MOV DPL,R5 ; MOVX @DPTR,A  (sector addr)
```

Word program, bank 15 `0xA37F` (bank 14 `0x8B51`):

```
90 AA AA 74 AA F0     AA -> AAAA
90 55 55 74 55 F0     55 -> 5555
90 AA AA 74 A0 F0     A0 -> AAAA
8C 85 8D 84           MOV 85h,R4 (DPH1) ; MOV 84h,R5 (DPL1)
D0 E0 F0              POP ACC (data byte) ; MOVX @DPTR,A   (target R4:R5)
```

The erase path also uses the two one-cycle SST commands: after the `0x30`
sector-erase it writes `0xB0` (**Erase Suspend**) to the fixed address
`0x00BA`, polls DQ6, restores the DSP port, then writes `0x30` (**Erase
Resume**) to `0x00BA` and verifies `0xFF` at the sector address. The values
line up exactly with the S29AL016J command table.

Read-back / copy-out, bank 15 `0xA3C2`: reads with `MOVC` for
`addr & 0xF000 != 0xF000`, and with `MOVX` (after setting `D01E` bit 2) for
the top 64 KB window, then stores to XRAM (`R3=1`) or IRAM.

### 3.3 Bus state around every command

```
MOV A,R7 ; ORL A,#40h ; MOV R7,A     ; flash bank/control argument
MOV R6,90h                            ; save P1
MOV DPTR,#D01Fh ; MOVX A,@DPTR        ; save DSP host port
CLR EA
MOV DPTR,#D01Fh ; MOV A,#BFh ; MOVX   ; park the DSP host port
MOV P1,R7                             ; select flash bank / bus mode
MOV 8Fh,#01h                          ; write-enable window open (SFR 0x8F)
... command sequence ...
MOV 8Fh,#00h                          ; close
```

`0x8F` is an SFR that is written **only** here (16 sites in the whole image, all
in this module). Its name is not present in the image; it is a write-enable or
flash-mode latch on the AudioDNA2. `D01E` bit 2 is toggled only for the
`0xF000-0xFFFF` read window (the vector/boot page of each bank).

Completion is DQ6 toggle polling (`MOVC A,@A+DPTR` twice, XOR bit 6), plus
the `0xB0` suspend / `0x30` resume pair in the erase path.

### 3.4 Reachability: the honest result

A whole-image scan finds **zero** static references to any of the six entry
addresses. Checked encodings: `LCALL`, `LJMP`, `AJMP`, `ACALL`,
`MOV DPTR,#entry` (far-call thunk), plus the 2- and 3-byte pointer forms. The
only hits for the 16-bit value are coincidental byte pairs inside data tables
(the script prints the counts separately).

```
bank 14 0x8A6A : call/jump/thunk encodings=0
bank 14 0x8B1C : call/jump/thunk encodings=0
bank 14 0x8B94 : call/jump/thunk encodings=0
bank 15 0xA298 : call/jump/thunk encodings=0
bank 15 0xA34A : call/jump/thunk encodings=0
bank 15 0xA3C2 : call/jump/thunk encodings=0
```

This is not "dead code": the updater log proves the *running image* erases and
programs 1 MB from 256-byte `0x7A` blocks, and this is the only programmer in
the image. The entry is reached through the update path, whose call edge the
linked image does not express as an address constant (it is the path that
`0x71` restarts the unit into). So:

> **The primitives are in the application image, not in a separate boot ROM or
> updater-only build.** The static call edge from update mode to the module is
> not resolved; the dynamic evidence (log) shows it must exist.

---

## 4. What the preset path actually does

The preset protocol is the gdigi/HMG message set. The dispatch table is at
**bank 7 `0x699E`**, 3-byte entries `<id> <0x6A> <handler_lo>`, terminated by
`7F 00 00`. 25 entries decode, including all twelve gdigi IDs:

```
11->6A7B 18->6A80 19->6A85 1B->6A76 20->6A16 21->6A93 22->6A1B
28->6A20 29->6A4E 2A->6A53 2B->6A58 2C->6A5D 2D->6A62 39->6A67
3A->6A0C 40->6A11 41->6A93 51->6A8A 55->6A2A 71->6A49 72->6A3A
73->6A3F 74->6A44 7A->6A93 7E->6A93
```

Two entries matter:

| ID | Handler | What it does |
|---|---|---|
| **`0x39` MOVE_PRESET** | `0x6A67` -> `LCALL 0xABD2` | reads `<srcBank><srcIndex><dstBank><dstIndex><name>\0<flags>`; on `dstBank==1` (USER) calls the far-call thunk `0x0B4B` -> **bank 15 `0xD8AD`**, then streams the preset with `0x0B51` -> **bank 15 `0xA895`** |
| **`0x71`** (updater "enter") | `0x6A49` -> `LCALL 0xE69E` | writes `0x10` into the frame, calls `0x0D6D` (`bank 15 0xD7F5`), then disables `ES`/the extra source/`EA` and **`LCALL 0x22FB`** = the bootstrap that zeroes XRAM `0xF000-0xF1FF`, clears IRAM, reloads SP and re-enters the C51 init at `0x242B` |

`0xD8AD` was already corrected once in this archive and the correction holds:
it pushes `0x10 0x5E 0x05 <cmd>` through `B8C6/B8E3/B8E8` into the `0xE800`
byte ring and clears the XRAM counters at `0x31:0x32+0x34/0x35`. `0xA895` is
the same ring's 7-bit packer (`0xF1A3` counter). That is a **MIDI/service
message path, not a storage driver**. `0x0B4B` is a far-call thunk
(`MOV DPTR,#D8AD ; LJMP 0x0399`), not a store.

So the save path this archive can see is: *validate payload -> update the RAM
slot table at XRAM `0xF9AF`/`0xF9B1` (descriptor index at `0xF912`) -> notify
the host*. The write to flash is not on that edge.

`0x7A` and `0x7E` decode to the "unsupported" stub (`MOV @R0,#FFh`), which is
independent proof that the **firmware-update protocol is not the 0x699E table**.
The updater's own wire protocol (reconstructed in
`07_open_source_tools/netupdaterclone_src/NetUpdaterClone.Core/MidiTargetDevice.cs`)
is `0x71` enter, `0x7B` flash map, `0x78` read map, `0x7A` 256-byte block,
`0x7E` ACK / `0x7F` NAK. That path is what restarts the unit via `0x71` and
then drives the flash module.

Also present in bank 15 around the driver: the service strings
`"RP 500"` `0x2C80`, `"UPDATE"` `0x2C92`, `"UPLOAD"` `0x2CB4`, and the bulk /
factory-reset status pool `"FLERR "` `0x524C`, `"RESTORE   "` `0x525C`,
`"PRESET  "` `0x5267`, `"BULKERR1"` `0x5279`, `"ALL DONE"` `0x5282`,
`"RESTORED  "` `0x528B`, `"FACT RST  "` `0x52A8`, `"ERR"` `0x52B3`. The
factory-reset procedure in the owner's manual (hold STORE at power-up ->
`FACt rSt` -> `reStOreD`) is the bulk restore of the preset store.

---

## 5. Capacity for 10 x 2048-byte user IR records

| Quantity | Value |
|---|---|
| One IR record | 2,048 B |
| Ten records | **20,480 B (20 KiB)** |
| S29AL016J sector (31 of 32 sectors) | **64 KiB** |
| Records per 64 KiB sector at 2 KiB each | **32** |
| Free in one sector after ten 2 KiB records | **44 KiB** (45,056 B) |
| The 1 MiB outside the update map | **1 MiB** = 16 x 64 KiB |
| Free `0xFF` inside the 1 MB code image | 161,722 B in 32 runs (unsafe, rewritten by updates) |

Erase granularity is the only real constraint: the driver erases with `0x30`
(sector erase) and the dominant sector is 64 KB, so changing one record means
read-modify-write of the whole sector. 10 x 2 KiB in one 64 KiB sector is
comfortable; it is also why the platform's release notes talk about "flash
memory code ... for smoother performance when storing presets" rather than a
byte-writable EEPROM.

If each IR were given its own sector (simplest wear/erase model) that is
10 x 64 KB = 640 KB — still inside the spare 1 MB, with 384 KB left.

---

## 6. Can the main firmware write non-volatile memory?

**Yes — the capability is in the application image.**

* `0x8A6A`/`0xA298` erase, `0x8B1C`/`0xA34A` program, `0x8B94`/`0xA3C2` read,
  all in the 1 MB image that the device executes from.
* The unit in the archived log performed a full 1 MB erase/program cycle from
  that image (4,039 x 256 B blocks accepted).
* The module is a normal C51 module (stack frame at `0x38`, registers R4:R5 =
  address, R3 = source space, R7 = bank), so it can be called from new code.

**What is *not* established:** which region the shipped preset store uses, and
the exact call edge from `MOVE_PRESET`/the STORE button to this module. A user
IR feature therefore needs one of:

1. **Reuse the existing path** if the preset region can be identified (static
   trace of the STORE button / bulk-restore handler to `0x8A6A`/`0xA298`, or a
   bus capture of a store). No new driver would be needed.
2. **A thin new caller** to the existing module: set `R4:R5` = sector address,
   `R7` = flash bank, `R3` = 1 for XRAM source, and call `0x8B1C`/`0xA34A`
   after `0x8A6A`/`0xA298`. This is the smallest safe change and does not
   touch the DSP path.
3. **An external store** only if the second megabyte turns out not to be
   wired — in which case there is no free NVM and the project needs a hardware
   change (or must sacrifice code-region sectors, which every firmware update
   erases).

The project is **not** blocked on "the device cannot write flash". It is
blocked on "the preset store's address map is not yet read out".

---

## 7. Table of storage-related routines

| # | Routine | Address (bank:offset) | Callers found | Port / command | Evidence |
|---|---|---|---|---|---|
| 1 | SST sector erase | `14:0x8A6A`, `15:0xA298` | **none static** (update path only) | `P1=0x40\|bank`; `D01F=0xBF`; `8F=1`; `AA@AAAA, 55@5555, 80@AAAA, AA, 55, 30@addr` | bytes in §3.2 |
| 2 | SST word program | `14:0x8B1C`, `15:0xA34A` | **none static** | same bus state; `AA@AAAA, 55@5555, A0@AAAA, data@addr` | §3.2 |
| 3 | SST read / copy-out | `14:0x8B94`, `15:0xA3C2` | **none static** | `MOVC` or `MOVX` with `D01E.2=1` for `0xF000-0xFFFF` | §3.1 |
| 4 | Module prologue / bus park | `14:0x8A6A`, `15:0xA298` (+0..0x1D) | same as #1 | `P1`, `D01F`, `8F` | §3.3 |
| 5 | Update-mode entry (`0x71`) | `7:0xE69E` (via `7:0x6A49`) | dispatch table `7:0x699E` | writes `0x10` frame, `LCALL 0x0D6D`, `LCALL 0x22FB` (bootstrap) | §4 |
| 6 | Preset dispatch table | `7:0x699E` (25 entries) | MIDI parser | 3-byte `<id><0x6A><lo>` | §4 |
| 7 | MOVE_PRESET handler | `7:0xABD2` (via `7:0x6A67`) | dispatch table | far-call `0x0B4B` -> `15:0xD8AD`; `0x0B51` -> `15:0xA895` | §4 |
| 8 | Service/MIDI notify | `15:0xD8AD` | `7:0x0B4B` thunk | `B8C6/B8E3/B8E8` -> `0xE800` ring; clears `0x31:0x32+0x34/0x35` | §4 |
| 9 | MIDI byte sink | `15:0xA895` | `7:0x0B51` thunk | 7-bit packer, `0xF1A3` counter, `0xE800` ring | §4 |
| 10 | Bulk-dump start | `7:0xB4BB` (via `7:0x6A80`, id `0x18`) | dispatch table | XRAM `0xFBF8`/`0xFBF2`/`0xFBF1`; `LCALL 0x0ABB`, `0xE9E3` | disassembly |
| 11 | Bulk-receive start | `7:0xE243` (via `7:0x6A85`, id `0x19`) | dispatch table | `LCALL 0xA474/0xDE62/0xDA55/0x0D31/0x0B63` | disassembly |
| 12 | Factory-reset status strings | `15:0x524C..0x52B5` | not traced | display pool (`FLERR`/`RESTORE`/`RESTORED`/`FACT RST`) | string dump |

("Callers found" is the static call graph only. #1-#4 have no static caller;
the rest are reachable from the MIDI dispatch table.)

---

## 8. Proven / inferred / not demonstrated

### Proven (measured, reproducible)

1. U26 is a `SST29AL016J70TFI02`, 2 MB, mounted next to U25 and on the same
   bus (photo + BOM + board note).
2. The firmware update region is exactly 16 x 64 KB = 1 MB, reported by the
   device itself (`0x7B` response in the archived log); 4,039 x 256 B blocks
   were written.
3. A complete SST sector-erase / word-program / read-back module is in the
   application image at `14:0x8A6A`, `14:0x8B1C`, `14:0x8B94` and
   `15:0xA298`, `15:0xA34A`, `15:0xA3C2`; the two copies are byte-identical;
   the same module is in every product image.
4. The module has **zero** static references (no call/jump/thunk/pointer).
5. There is no serial EEPROM / SPI flash: no `MOVX` block interface, no
   bit-banged clock/data pair (max 5 port-bit toggles per 256 B), no battery.
6. The preset dispatch table is at `7:0x699E` (25 entries, all 12 gdigi IDs);
   `MOVE_PRESET` is `0x39`; the `0x7A`/`0x7E` updater opcodes are *not* in it.
7. `0xD8AD` and `0xA895` are MIDI/service ring emitters, not storage.

### Inferred (consistent with all evidence, not proven)

1. User presets live in U26 (no other NVM exists, and the manual says they
   persist).
2. The user-data region is the 1 MB of U26 outside the 1 MB update map
   (the only region a firmware update does not rewrite). The GSP1101 C63 note
   — "factory reset (including after an update) doesn't erase your user
   cabinets" — is the platform-level precedent.
3. The flash module's `bank` argument selects the second megabyte through the
   P1 spare bit; the exact bit and its idle level are unknown.
4. The `0x71` handler's `LCALL 0x22FB` is how the updater takes the unit out
   of the application into the update path.

### Not demonstrated (do not treat as fact)

1. The physical address range of the preset store, and the preset record size.
2. The static call edge from `MOVE_PRESET` / STORE / bulk-restore to the flash
   module.
3. The P1 bit -> flash `A19` mapping (needs the schematic or an EPM3032A/CPLD
   image; none is in the archive).
4. U29's part number and role.
5. Whether a firmware update preserves the preset region on *this* product
   (it does on the GSP after C63; the RP500 release notes were not found).
6. That the second megabyte is wired at all. If it is not, the store must be
   inside the 1 MB image and every update would erase it.

---

## 9. Reproduce

```powershell
python 04_analysis_scripts\agent_storage_scan.py
```

Outputs:

| File | Contents |
|---|---|
| `05_evidence/agent_storage_movx.tsv` | every MOVX target with read/write counts, sites and a class column (low-XDATA rows are the data-table fragments discussed in §1.1) |
| `05_evidence/agent_storage_retained.tsv` | every >=128 B all-`0xFF` run, bank:offset, length |
| `05_evidence/agent_storage_routines.tsv` | the §7 table, with the first 8 bytes of every entry |
| `05_evidence/agent_storage_scan.json` | machine-readable summary (module, corpus, update segments, dispatch, module MOVX) |

The script uses only `d51.py` and the shipped images. It performs a
recursive-descent reachability pass so data tables cannot invent MOVX pairs,
disassembles the 414-byte flash module explicitly (it is unreferenced, so a
reachability pass would otherwise miss it), and re-derives the command bytes
and the updater map.
