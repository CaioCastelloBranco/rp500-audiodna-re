# RP500 parameter tables and CAB_TYPE

**Image:** `01_source_firmware/rp500_v20.bin` (1,048,576 bytes = 16 × 64 KiB;
offset == CPU address). Cross-checks: `rp500_v12.bin`, `rp500_v14.bin`,
GSP C63 176-name model (`05_evidence/2026-12-01_gsp_param_index.tsv`).
**Status:** static only; nothing was flashed or executed. **Tools:** byte
analysis plus `04_analysis_scripts/d51.py` (8051 disassembler); no Ghidra project
was opened. **Reproduce:** `python 04_analysis_scripts/agent_params_tables.py`
(and `--image .../rp500_v14.bin`).

> **Parent note (2026-12-01).** §5.5's handler addresses (`0x2D -> 0x8BCD`,
> `0x39 -> 0xABD2`) use the shifted dispatch table. The corrected mapping is
> `0x2D -> 0x6A5D -> 0xB80C`, `0x39 -> 0x6A62 -> 0x8BCD`,
> `0x3A -> 0x6A67 -> 0xABD2`; see
> `2026-12-01_rp500_dispatch_correction.md`. The name-table, preset-record and
> bank-11 findings below are unaffected.

> **Headline.** The RP500 firmware has **one** index→name table (104 fixed-size
> label records in bank 6) but **no proven index→type/range/default descriptor
> table**. The GSP-style 176 × 2-byte name-pointer index table does **not** exist
> in the RP500 image. The only candidate, bank 6 `0xC345`, is a 5-byte-per-entry
> table whose slot/value semantics are **unresolved**. `CAB_TYPE` is label entry
> **25** (GSP index **22**, parameter number `0x1667`); its RP500 value encoding
> and its storage in a preset are **not demonstrated** — see §5.

---

## 1. The one real index→name table: bank 6 `0xC563`, 104 × 18 bytes

`WAH_ONBY` is at bank 6 `0xC563`; every following label is exactly `0x12`
(18) bytes later:

```
0xC563 + 0x12*i,  i = 0..103
  +0x00  char name[]   ASCII, NUL-terminated, NUL/space padded to 18 bytes
```

| i | bank 6 | name | i | bank 6 | name |
|---:|---|---|---:|---|---|
| 0 | `0xC563` | `WAH_ONBY` | 18 | `0xC6A7` | `AMP_ONBY` |
| 1 | `0xC575` | `WAH_TYPE` | 19 | `0xC6B9` | `AMP_TYPE` |
| 2 | `0xC587` | `WAH_VOLUME` | 20 | `0xC6CB` | `AMP_GAIN` |
| 3 | `0xC599` | `WAH_PEDAL` | 21 | `0xC6DD` | `AMP_LEVEL` |
| 4 | `0xC5AB` | `COMP_ONBY` | 22 | `0xC6EF` | `AMPEQ_BASS` |
| 5 | `0xC5BD` | `COMP_TYPE` | 23 | `0xC701` | `AMPEQ_MID` |
| 6 | `0xC5CF` | `COMP_ATTACK` | 24 | `0xC713` | `AMPEQ_HIGH` |
| 7 | `0xC5E1` | `COMP_TONE` | **25** | **`0xC725`** | **`CAB_TYPE`** |
| 8 | `0xC5F3` | `COMP_SUSTAIN` | 26 | `0xC737` | `EQ_ONBY` |
| 9 | `0xC605` | `COMP_LEVEL` | 27 | `0xC749` | `EQ_BASS` |
| 10 | `0xC617` | `STOMP_ONBY` | 28 | `0xC75B` | `EQ_MID` |
| 11 | `0xC629` | `STOMP_TYPE` | 29 | `0xC76D` | `EQ_HIGH` |
| 12 | `0xC63B` | `STOMP_GAIN` | 30 | `0xC77F` | `EQ_BASS_FREQ` |
| 13 | `0xC64D` | `STOMP_LEVEL` | 31 | `0xC791` | `EQ_MID_FREQ` |
| 14 | `0xC65F` | `STOMP_PARAM1` | 32 | `0xC7A3` | `EQ_HIGH_FREQ` |
| 15 | `0xC671` | `STOMP_PARAM2` | 33 | `0xC7B5` | `EQ_BASS_BANDWIDTH` |
| 16 | `0xC683` | `STOMP_PARAM3` | 34 | `0xC7C7` | `EQ_MID_BANDWIDTH` |
| 17 | `0xC695` | `STOMP_PARAM4` | 35 | `0xC7D9` | `EQ_HIGH_BANDWIDTH` |

The full 104-row list is in `05_evidence/agent_params_labels.tsv` and in the
script output. The last two records are **both** `LFO2_WAVE` (`0xCC8F`,
`0xCCA1`); the array ends at `0xCCB3`, where a ramping numeric table begins.
No other copy of `CAB_TYPE` / `AMP_ONBY` / `WAH_ONBY` exists anywhere in the
image (one occurrence each).

**Cross-version:** the same 104-record array exists in v12 and v14, with
`CAB_TYPE` still at index 25:

| image | `WAH_ONBY` (index 0) | `CAB_TYPE` (index 25) | delta |
|---|---|---|---|
| v12 | bank 6 `0xC21D` | bank 6 `0xC3DF` | `0x1C2` = 25×`0x12` |
| v14 | bank 6 `0xD13C` | bank 6 `0xD2FE` | `0x1C2` |
| v20 | bank 6 `0xC563` | bank 6 `0xC725` | `0x1C2` |

**What the surrounding bytes say.** The array is embedded in a generated
C-source preset template (bank 6, immediately before the labels):

```
0xC40A "COMPR"   0xC410 "DIST"   0xC415 "CHO/FX"   0xC41C "DELAY" 0xC422 "REVERB"
0xC499 " parameters per preset"
0xC4B7 "//Pres "  0xC4CB "PRG Name"
0xC4E3 ", // Fast tbl group count"  0xC4FD ", // Zmem count"  0xC50D ", // Cmem count"
0xC534 "// MaxZCregCnt= 0x"  0xC551 "// Data count= 0x"
```

So this label array is part of a build/serialisation resource (it describes the
preset-file/`PRG` layout), not necessarily the live UI index. It is nevertheless
the only index→name map in the firmware, and the same ordinal is stable across
three builds. Calling it "the RP500 parameter index space" is an **inference**;
what is proven is that it is a 104-entry label list and `CAB_TYPE` is entry 25.

---

## 2. Negative result: there is no 2-byte name-pointer table

The GSP model addresses a parameter by an index whose table entry is a 2-byte
big-endian pointer into a packed name pool. The RP500 has no equivalent:

* Scanned every bank, both byte parities, for a maximal run of ≥ 8 consecutive
  2-byte big-endian values that equal one of the 104 label addresses
  (`0xC563 + 0x12*i`). **No run of even 8 exists** (script §7).
* Consequently there is no RP500 analogue of the GSP 176-entry name-pointer
  index table (archived as bank 8 `0xE8EC` in the C63 evidence TSV) that points
  at the RP500 label array.

The bank 11 table at `0x35E8` is **not** that table:

```
bank 11 0x35E8 .. 0x3774:  100 × u32 big-endian
  0x00008527, 0x00009240, 0x00009F5A, 0x0000AC73, ... 0x0005960E
  successive values increase by 0xD19 / 0xD1A (linear CPU addresses)
```

The values are linear addresses, not label pointers (labels are at `0xC563…`,
outside every target). Only 6 of the 100 targets land inside the 40-record preset
region of §3, and always at a **non-zero offset inside a record** (e.g. `0x8527`
= preset 22 + `0x36E`), so they are not 987-byte record starts either. The role of
this 100-entry table is **not established**; it is not a parameter descriptor
table and not a name table.

---

## 3. The block before the labels: an unresolved 5-byte table

Immediately before the generated strings is a compact table. It is the closest
thing to a parameter descriptor/default table in the image, so it is recorded
byte-for-byte — but **its field semantics are not established** and it is not
claimed to be the descriptor table.

```
bank 6 0xC345: u8 count = 0x24 (36)
bank 6 0xC346 + 5*k, k = 0..35:
    +0  u8 slot id
    +1  4 bytes (big-endian field)
ends at 0xC3F9;  0xC3FA..0xC403 = 00;  then the strings at 0xC404
```

Selected records (exact bytes):

| slot | bytes | as BE u32 | | slot | bytes | as BE u32 |
|---:|---|---:|---|---:|---|---:|
| `0x00` | `02 00 00 00` | `0x02000000` | | `0x14` | `20 00 00 00` | `0x20000000` |
| `0x01` | `00 80 00 00` | `0x00800000` | | `0x15` | `00 00 10 00` | `0x00001000` |
| `0x04` | `00 00 00 96` | `0x00000096` | | `0x19` | `ff fc 00 00` | `0xFFFC0000` |
| `0x07` | `40 00 00 00` | `0x40000000` | | `0x24` | `10 00 00 00` | `0x10000000` |

Two encodings fit individual entries and neither fits all: some values are
exact multiples of 2^24 (Q8.24-like: `0x02000000` = 2.0, `0x40000000` = 64.0,
`0xFFFC0000` = −0.015625), others are small 16-bit-looking values
(`0x00000188` = 392, `0x000024C0` = 9408, `0x000007FF` = 2047). No single
type/min/max/default interpretation was found, and no code site references this
table directly (no `MOV DPTR,#C345`; it is not reached from the preset handlers
of §5.5).

**Cross-version:** the same 5-byte shape exists but its content/count changes:

| image | count byte | table | notes |
|---|---|---|---|
| v12 | `0x23` (35) at `0xC010` | slots `0x00..0x1F,0x21,0x24,0x25` | same skeleton as v20 |
| v14 | `0x4C` (76) at `0xCE62` | slots `0x00..0x3E`, then `0x45,0x46,0x49..0x53` | denser |
| v20 | `0x24` (36) at `0xC345` | slots `0x00..0x1F,0x21,0x24,0x25,0x26` | this image |

The bytes `ff fc 00 00` sit at slot **`0x19`** in v20 but at slot **`0x24`**
in v14, while `CAB_TYPE` is label entry 25 in every build. So either the slot is
not the label ordinal, or the default value changed between builds; the evidence
does not decide. The table is therefore reported as **unresolved**, and slot
`0x19` is *not* claimed to be the `CAB_TYPE` default.

---

## 4. Preset record layout (proven)

The built-in preset array is 40 records of **987 (0x3DB)** bytes:

```
v20: 0x2CE7 + 0x3DB*k, k = 0..39
v12: 0x2B67 + 0x3DB*k          v14: 0x2B67 + 0x3DB*k
```

Names: `RECTO, COOL CHO, SOLO DLY, BOOG MAN, SMTHJAZZ, PLEXIDRV, SUPRCLYD,
VOXDELAY, WHAMMY, ACOUSTIC, CHORUSFX, OVRDRVFX, DLYRVBFX, SPRINGFX, PHSDLYFX,
WAH FX, WHAMMYFX, DRTFLGFX, TAPDLYFX, EQBST FX, BIGN BAD, MTL HEAD, METALCLN,
MOSHMELO, L O G, SOLODUDE, BLACKLBL, ANGLDETH, IN2DVOID, KILLER, BACKWRDS,
PUNKISH, FUNKYCLN, RUMBLE, HAZY, WAHS UP, FAZEDOUT, ECHOHEAD, FUZZKING,
JUMP PNL` (`05_evidence/agent_params_presets.tsv`).

Layout (holds byte-for-byte for records 0–38; record 39 is the terminator):

| offset | size | content |
|---|---:|---|
| `+0x000` | 10 | preset name, space-padded ASCII |
| `+0x00A` | 2 | `00 00` |
| `+0x00C` | 2 | per-preset tag, big-endian (RECTO `0x6111`, COOL CHO `0x6011`, SOLO DLY `0x5C11`, MOSHMELO `0x5A13`, JUMP PNL `0x6111`) |
| `+0x00E` | 882 | **147 records of 6 bytes**: `{u8 type, u8 id, u32 value}` (BE) |
| `+0x380` | 91 | 13 × 7-byte "fast table" groups |
| `+0x3DB` | — | end of record / next name |

* Types observed in the 39 good records: `0x00,0x01,0x02,0x03,0x04`; ids
  `0x00..0xFF` (142 distinct).
* RECTO stream head (verbatim):
  `02 1A 062433B7 | 02 1C 10000000 | 02 1D 00000000 | 02 1B 10000000 |
   02 1A 10000000 | 02 3A 10000000`.
* The template strings in §1 name exactly these sections (`Fast tbl group
  count`, `Zmem count`, `Cmem count`, `Data count`), so this is a compiled DSP
  program/coefficient record, not a raw array of 104 parameter bytes.
* Record 39 (`JUMP PNL`) has 145 stream records and a 103-byte tail; it is the
  last record and its shape differs.

This also shows that `0x35E8`'s 3353-byte stride (§2) does not describe these
records.

---

## 5. CAB_TYPE — what is proven, and what is not

### 5.1 Index (proven)

`CAB_TYPE` is label entry **25** in the RP500 array: bank 6 `0xC725` in v20,
`0xC3DF` in v12, `0xD2FE` in v14. Entry 25 is reached as
`WAH_ONBY + 25×0x12` in all three.

The GSP 176-name model places `CAB_TYPE` at **index 22**. The RP500 inserts
`AMPEQ_BASS/MID/HIGH` at positions 22–24 in its label list, so the label
ordinal becomes 25. This is a consequence of the list edit (§6), and it means
the RP label ordinal is **not** the GSP index.

The GSP also carries a numeric **parameter number** for each index:
`0x1651 + index` (CAB_TYPE = `0x1667`, index 22). That is verified in GSP C63
17-byte UI descriptor records at bank 9 `0x6569` / `0x657A`
(`08_ghidra_banks/gsp_c63_bank09.bin`), whose bytes `+9/+10` are `16 67`:

```
0x6569: 57 58 05 ed 09 0a 00 00 23 16 67 20 5b 07 5a 98 00
0x657A: 57 58 0f 23 09 0a 00 00 23 16 67 20 5b 07 5a 98 00
```

The **RP500 image has no equivalent 17-byte descriptor table**: a scan for
17-byte records whose `+9/+10` field increments by 1 over ≥15 records finds
none, and the `0x1667` byte pairs in the RP500 image are inside numeric tables
(bank 11 `0xD084`, bank 13 `0xDB8C`), not descriptor records. So the RP500's
own protocol/parameter number for `CAB_TYPE` is **not demonstrated**; only the
label ordinal (25) and the GSP number (0x1667 / index 22) are proven, and they
must not be conflated.

### 5.2 Value space (partly proven)

Two cab tables exist and are stable in content:

```
bank 4 0x478E: 28 × BE16 pointers to NUL-terminated names
  0 CHAMP1X8  1 DLUX1X12 ... 25 DIRECT  26 DREAD AC  27 JUMBO AC
bank 7 0x51A0 (v20): 27 × LE16 DSP ids for names 0..26
  571 572 573 623 624 577 576 613 626 579 614 616 584 583 622 625
  609 611 618 619 620 621 612 608 585 570 607
  (no id for name 27, JUMBO AC)
```

The same 27-id sequence appears at v12 bank 5 `0x3F0B` and v14 bank 5
`0x3EE1`, so it is factory data, not a v20 artefact.

This supports a **28-value** cab selector (0..27), with a 27-entry
index→DSP-id table. It does **not** prove whether `CAB_TYPE` stores the name
index (0..27) or the DSP id (570..626), because no code site was found that
reads a `CAB_TYPE` field and indexes either table (`MOV DPTR,#478E` and
`MOV DPTR,#51A0` do not occur; both are reached by a computed base, per the
earlier cab-table evidence).

### 5.3 Default (not demonstrated)

No default is asserted. The only candidate — slot `0x19` of the §3 table
(`ff fc 00 00`) — cannot be confirmed: the table's slot numbering and 4-byte
encoding are unresolved, and the same bytes sit at slot `0x24` in v14. No other
per-parameter default record was found.

### 5.4 Where it lives in a preset (not demonstrated)

The preset is a compiled DSP program (§4). The cab choice appears to be
**compiled into the stream**, not stored as one field: RECTO and ACOUSTIC are
identical through stream record 5, then diverge from record 6 onward in both
register ids and values:

```
RECTO     rec 6..13:  3D 0C445761 | 3F 00004986 | 4A 1032E781 | 4B F3806ACB |
                      4C 0C4CADB3 | 41 0EF2A074 | 40 010D5F8B | 3E 0000338C
ACOUSTIC  rec 6..13:  4D 054AC83B | 41 0FE26EE3 | 40 001D911C | 3D 0F777777 |
                      43 0FFFE842 | 42 000017BD | 3E 00006531 | (next 01 F1 ...)
```

A scan of the 39 good records for the 27 cab ids (570…626 = `0x023A…0x0272`) as
2-byte values finds 219 matches, but every match starts with a `0x02` byte in a
type/id or data position (`0x023A` = 570 = DIRECT is literally `02 3A`, the
header of a stream record type `0x02`/id `0x3A`), and none is at a common
stored-cab offset. No 4-byte cab id and no fixed-offset small-index field was
found either.

### 5.5 How the preset handlers treat parameters (proven control flow)

* `0x2D` (`RECEIVE_PRESET_PARAMETERS`) → bank 7 `0x8BCD`: a TLV/record loader.
  It reads a 4-byte header, requires one header field ∈ {1,4}, optionally copies
  ≤10 bytes to XRAM `0xFBE1`, checks a length against `< 0x64`, and calls
  `0xB8DA` with the buffer base `0xFB7A`. There is **no table lookup by a
  parameter index** in this path.
* `0x39` (`MOVE_PRESET`) → bank 7 `0xABD2`: copies preset data through the XRAM
  `0xF9AF` 3-byte index table (two bytes of pointer + one byte), then commits a
  slot. Again no `CAB_TYPE` field read.
* The only descriptor walker is `0xD8B9`: 45 slots at XRAM `0xF912` (2-byte
  code-space pointers); each pointed-to descriptor supplies a handler at
  `+0/+1` and flags at `+2/+3`, and the handler is called via `CLR A; JMP @A+DPTR`
  (`0x188A`). Slots are zeroed at `0xE8C2` and filled at runtime. This is a
  runtime **subsystem registry**, not a parameter type/range/default table; no
  slot was tied to `CAB_TYPE`.
* The only fixed descriptor sent to the DSP is the 24-byte block at bank 15
  `0x2E3B` (bank 14 `0x2DC2`):
  `c9 12 12 34 12 10 00 09 01 01 0c 50 0a 20 01 00 12 ab 02 0a ed 02 00 1f`.
  Its byte 0 (`0xC9`) is unexplained and is not shown to be a cab selector.

**Conclusion for `CAB_TYPE`:** index is proven (25); value space is constrained
but not proven (0..27 name index vs 570..626 DSP id); default and the exact
preset-record location are **not demonstrated**. The firmware design
(compiled per-preset DSP programs) is consistent with the cab being part of the
compiled program rather than a stored scalar, but that remains an inference.

---

## 6. Cross-check against the GSP 176-parameter model

Alignment is exact-name `difflib` over `05_evidence/2026-12-01_gsp_param_index.tsv`
(176 names) against the RP label array (104 names):

```
equal    GSP[  0: 22] == RP[  0: 22]     WAH_ONBY … AMP_LEVEL
insert   RP[ 22: 25]  AMPEQ_BASS, AMPEQ_MID, AMPEQ_HIGH
equal    GSP[ 22: 30] == RP[ 25: 33]     CAB_TYPE, EQ_ONBY … EQ_HIGH_FREQ
insert   RP[ 33: 36]  EQ_BASS_BANDWIDTH, EQ_MID_BANDWIDTH, EQ_HIGH_BANDWIDTH
equal    GSP[ 30: 66] == RP[ 36: 72]     GATE … VOLUME_POST
insert   RP[ 72: 77]  TREDAL1_PARAM, TREDAL1_PARAM_L, TREDAL1_POS, MIN, MAX
equal    GSP[ 66: 76] == RP[ 77: 87]     TONELIB … PRESET_LEVEL
insert   RP[ 87: 94]  VSW_TREDAL1_MIN/MAX, LFO1_PARAM/PARAM_L/POS/MIN/MAX
equal    GSP[ 76: 78] == RP[ 94: 96]     LFO1_SPEED, LFO1_WAVE
insert   RP[ 96:101]  LFO2_PARAM, LFO2_PARAM_L, LFO2_POS, LFO2_MIN, LFO2_MAX
equal    GSP[ 78: 80] == RP[101:103]     LFO2_SPEED, LFO2_WAVE
GSP[ 80:176] omitted in RP;  RP[103] = duplicate LFO2_WAVE
```

* **Shared:** all 80 names of GSP `0..79` are present in the RP list, in the
  same relative order.
* **RP-only additions:** the three `AMPEQ_*` names (moved from the GSP tail at
  83–85), the three `EQ_*_BANDWIDTH` names (moved from 86–88), the `TREDAL1_*`
  block, `VSW_TREDAL1_*`, and the LFO `PARAM/PARAM_L/POS/MIN/MAX` groups.
* **GSP-only:** everything from GSP index 80 on — `Fx_loop_OnBy`,
  `Seamless_Hold/Ramp`, `ASSIGNLINK_1..8_*` (48), `DEL_DIVISION`, the `FcCc*`/
  `ExtCc*` sends, `WAH_FC_*`, `STOMP_PARAM5..8`, the per-block dry/pan fields,
  routing fields, `CAB_EN_XLR_LPF`, `WAH_CC_THRESH/TOGGLE`.
* **Not a subset / not a superset:** the RP500 list is a *modified derivative*
  of the GSP list: it keeps the GSP order where names are shared but inserts
  product-specific groups and drops the GSP modulation/routing tail. That is
  why `CAB_TYPE` shifts 22 → 25 while later entries shift much further
  (e.g. `TONELIB` 66 → 77).
* The protocol is shared (gdigi IDs, §5.5), but the **parameter id space is not
  proven to be the GSP 176-numbering**. The RP label ordinal and the GSP index
  only coincide for the first 22 names; `CAB_TYPE` is GSP index 22 (parameter
  number `0x1667`) but RP label ordinal 25.
* The GSP's numeric identity (`0x1651 + index`) and its 17-byte UI descriptor
  table have **no counterpart in the RP500 image** (no such descriptor table;
  the only `0x1667` pairs are numeric data).

---

## 7. Proven / inferred / not demonstrated

### Proven (bytes re-readable from the image / script output)

1. Bank 6 `0xC563`: 104 labels, stride `0x12`, name at `+0`; last two are
   `LFO2_WAVE`; `CAB_TYPE` at index 25 (`0xC725` v20, `0xC3DF` v12, `0xD2FE`
   v14).
2. No 2-byte big-endian pointer table (≥8 entries) in any bank points at a
   label start; the GSP-style 176×2 name-pointer table is absent.
3. The bank 6 `0xC345` table is `{u8 slot, u32 BE}` × 36 in v20 (35 in v12,
   76 in v14). Its slot/value semantics are **unresolved**; it is not proven to
   be an index→type/range/default table, and its slot numbering does not match
   the label ordinal consistently across builds.
4. The preset array is 40 × 987 bytes (`0x2CE7` v20, `0x2B67` v12/v14), with
   the header/147×6-byte-stream/91-byte-block layout of §4; records 0–38 share
   the shape, record 39 is the terminator.
5. Bank 11 `0x35E8`: 100 × BE32 linear addresses, ~`0xD19` apart,
   `0x8527 … 0x5960E`; not name pointers and not 987-byte record starts.
6. The cab name table (28) and cab-id array (27, ids 570…626) exist and are
   content-stable across v12/v14/v20 (at different addresses).
7. `0x2D`/`0x39` handlers do not index a parameter descriptor table; the
   `0xF912` 45-slot table is a runtime handler registry; the 24-byte DSP
   descriptor is at bank 15 `0x2E3B`.

### Inferred (plausible, not proven)

* The 104-label array is the firmware's parameter index space (ordinal 0..103).
  It is only proven to be a label list in a generated preset template.
* `CAB_TYPE`'s value is a 0..27 index into the 28-name table; the DSP id is the
  matching entry of the 27-id array (JUMBO AC has no id).
* The cab choice is compiled into the per-preset DSP stream rather than stored
  as a scalar.

### Not demonstrated

* Any index→type/range/default record for the 104 parameters.
* The RP500's protocol/parameter number for `CAB_TYPE` (the GSP number is
  `0x1667`, GSP index 22; the RP label ordinal is 25).
* `CAB_TYPE`'s default value.
* Whether `CAB_TYPE` stores 0..27 or 570..626.
* The exact byte/field in the 987-byte preset record that represents the cab.
* The meaning/consumer of the bank 11 `0x35E8` 100-entry table.

---

## 8. Reproduce

```
python 04_analysis_scripts/agent_params_tables.py
python 04_analysis_scripts/agent_params_tables.py --image 01_source_firmware/rp500_v14.bin
```

Artifacts added (new files only):

* `04_analysis_scripts/agent_params_tables.py`
* `05_evidence/agent_params_report.md` (this file)
* `05_evidence/agent_params_labels.tsv` (104 rows: index, bank6 offset, name)
* `05_evidence/agent_params_presets.tsv` (40 rows: record, offset, name, tag, header bytes)

No tracked file was edited and no commit was made.
