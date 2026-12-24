# GSP1101 (C63) — what happens when `CAB_TYPE` selects a USER slot

**Date:** 2026-12-01
**Image:** GSP1101 C63, corrected flat extraction
(`%TEMP%\opencode\c63_flat.bin`, bank *k* at `k*0x10000`).
**Method:** static only (disassembly with `04_analysis_scripts/d51.py`, byte
scans). Nothing was flashed, no hardware, no runtime simulation.
**Scripts:** `04_analysis_scripts/agent_gspcab_param_store.py`,
`agent_gspcab_cab_ui.py`, `agent_gspcab_stage_path.py`,
`agent_gspcab_callgraph.py`. Outputs kept as
`05_evidence/agent_gspcab_*.log`.
**Scope note:** this report covers (a) UI/selection mapping and (b) staging /
stream start. It does **not** re-derive the user-cab store (flash) read path;
that is item (c) and is deliberately left to the store-path analysis.

---

## 0. One-paragraph answer

`CAB_TYPE` is parameter **index 22**; its value is one byte in the 176-byte
XRAM parameter array at **`0x2D7E`**, i.e. **`0x2D94`**, and its UI identity is
parameter number **`0x1667`**. Writing it goes through a completely generic
code path — read the parameter number from a descriptor, subtract `0x1651`,
range-check against `0xB0`, store at `0x2D7E+index`. **No instruction in the
C63 image tests the cab value for "user slot"**: the only two references to
`0x2D94` are duplicates of a derived-flag rule that compares the cab value
with `0x19` (25) and only runs while the `CAB_EN_XLR_LPF` byte is `>= 100`.
The 64-byte ring at `0x1483` has a **known producer** (the DSP command
enqueue primitive at bank 14 `0xCE62` / bank 15 `0xC435`, which has a
hard-coded `base == 0x1483` branch that increments `0x14C3`), but its callers
are the DSP command/response builder and the DSP power-on sequence, **not the
parameter writer**. The DSP byte stream is started by `MOV 19h,#01` at bank 15
`0xD542` (mirror bank 14 `0xDAB7`), reached only from the bank-15 DSP setup
block at `0xCF08`/`0xCF6D`. So, in this image, setting `CAB_TYPE` to a USER
slot stores a byte and (at most) updates a derived XLR-LPF flag; it does not
load a record into `0x1483`, does not set `0x14C3`, and does not enable
`IRAM 0x19`. The separate "audition/commit" is a **host packet** (SysEx `0x73`,
sub-opcode `0x30`) that goes to the bank-10 flash store `0x9D8D` and does not
touch the staging cells either (§3.9).

---

## 1. The parameter model (all proven from bytes)

### 1.1 Name table — bank 8 `0xE8EC`

176 consecutive big-endian pointers to NUL-terminated ASCII names in bank 8.
Verified entries (script 1):

| index | name pointer | name | value cell | id |
|---:|---:|---|---:|---:|
| 19 | `0xDF95` | `AMP_TYPE` | `0x2D91` | `0x1664` |
| **22** | **`0xDFB1`** | **`CAB_TYPE`** | **`0x2D94`** | **`0x1667`** |
| 173 | `0xE7F8` | `CAB_EN_XLR_LPF` | `0x2E2B` | `0x16FE` |
| 175 | `0xE815` | `WAH_CC_TOGGLE` | `0x2E2D` | `0x1700` |

### 1.2 Value array — XRAM `0x2D7E`, 176 bytes

* the routine at bank 0 `0xCD09` (which clears the parameter array before
  formatting) clears it byte by byte — this is the array's zero-initialiser:
  ```
  CD0A: 90 2d 6e   MOV DPTR,#2D6Eh      ; index cell
  CD14: 94 b0      SUBB A,#B0h          ; 176
  CD18: 74 7e      MOV A,#7Eh
  CD1E: 34 2d      ADDC A,#2Dh          ; address = 0x2D7E + index
  CD23: f0         MOVX @DPTR,A         ; = 0
  ```
* UI setter: bank 9 `0xE000` (inside the descriptor accessor `0xDFE5`)
  ```
  E018: 74 09      MOV A,#09h
  E01A: 93         MOVC A,@A+DPTR       ; descriptor byte +9
  E01C: 74 0a      MOV A,#0Ah
  E01E: 93         MOVC A,@A+DPTR       ; descriptor byte +10
  E020: 94 51      SUBB A,#51h
  E024: 94 16      SUBB A,#16h          ; value -= 0x1651  (id -> index)
  E02F: 94 b0      SUBB A,#B0h          ; bounds: index < 176
  E044: 24 7e      ADD A,#7Eh
  E049: 34 2d      ADDC A,#2Dh          ; 0x2D7E + index
  E04E: f0         MOVX @DPTR,A         ; store the new value
  ```
  `CAB_TYPE` id `0x1667 - 0x1651 = 0x16 = 22` → cell `0x2D94`.

### 1.3 Parameter numbers are `0x1651 + index`

Confirmed by the `SUBB A,#0x51` / `SUBB A,#0x16` pair above and by the
descriptor bytes in bank 9 (§2.2). Index 0 (`WAH_ONBY`) therefore has number
`0x1651`; the last parameter (175) is `0x1700`.

---

## 2. Q1 — the parameter-write path for `CAB_TYPE`

### 2.1 There is no per-index dispatch and no "index == 22" test

A byte scan of all 16 banks (including the common `0x0400-0x1200` block) for
`CJNE A,#16h` (`B4 16`) finds **one** hit, bank 7 `0x3DC2`, and it lies in
data (the surrounding bytes decode to nonsense). `CJNE Rn,#16h`
(`B8..BF 16`) does occur (`b04:5F1D`, `b06:6571`, `b09:6010`, …), but those are
register/loop comparisons. The only 16-bit `#0x16` range test on a
parameter-like value is `b05:E06C..E074` (`CMP value,0x16` → three display
formatting branches), and its input is a local 16-bit value, not a load from
`0x2D94`.

Because `0x2D94` has exactly two readers (§2.3), **no instruction anywhere
compares the cab value with 22**. The "user slot" boundary the task expected
is absent.

The setter is a **property-style** accessor: it is handed a pointer to a
17-byte UI descriptor, reads the parameter number from `+9/+10`, converts it
to an array index (`-0x1651`) and stores. Callers pass different descriptors;
the code never looks at which index it got.

### 2.2 Where the UI describes `CAB_TYPE`

Bank 9 `0x6500`–`0x6700` is a table of 17-byte descriptors. Exactly two of
them carry the parameter number `0x1667`, at records:

```
b09:6571  57 58 05 ed 09 0a 00 00 23 | 16 67 | 20 5b 07 5a 98 00
b09:6582  57 58 0f 23 09 0a 00 00 23 | 16 67 | 20 5b 07 5a 98 00
```

The `16 67` sits exactly at record offset `+9/+10` in both (the two records
are 17 bytes apart), which is the layout the accessor expects. Neighbouring
records carry `0x1666` (index 21, `AMP_LEVEL`) at `b09:654B` and `0x1668`
(index 23, `EQ_ONBY`) at `b09:663E`, i.e. the descriptor order follows the
parameter order.

### 2.3 The only place the cab value is interpreted numerically

Two byte-identical copies, bank 0 `0xCF6D` and `0xD71C` (the second is a
duplicate of the same routine). Full byte string:

```
CF55: 90 2e 2b   MOV DPTR,#2E2Bh      ; CAB_EN_XLR_LPF (index 173)
CF58: e0         MOVX A,@DPTR
CF59: c3         CLR C
CF5A: 94 64      SUBB A,#64h
CF5C: 40 25      JC CF83               ; only if value >= 100
CF5E: 90 2d 91   MOV DPTR,#2D91h      ; AMP_TYPE (index 19)
CF61: e0         MOVX A,@DPTR
CF62: ff         MOV R7,A
CF63: 64 34      XRL A,#34h
CF65: 60 17      JZ CF7E               ; amp == 0x34 -> LPF = 0
CF67: ef         MOV A,R7
CF68: b4 35 02   CJNE A,#35h,CF6D
CF6B: 80 11      SJMP CF7E             ; amp == 0x35 -> LPF = 0
CF6D: 90 2d 94   MOV DPTR,#2D94h      ; CAB_TYPE (index 22)
CF70: e0         MOVX A,@DPTR
CF71: c3         CLR C
CF72: 94 19      SUBB A,#19h
CF74: 50 08      JNC CF7E               ; cab >= 25 -> LPF = 0
CF76: 90 2e 2b   MOV DPTR,#2E2Bh
CF79: 74 01      MOV A,#01h
CF7B: f0         MOVX @DPTR,A          ; LPF = 1
CF7C: 80 05      SJMP CF83
CF7E: e4         CLR A
CF7F: 90 2e 2b   MOV DPTR,#2E2Bh
CF82: f0         MOVX @DPTR,A          ; LPF = 0
```

This is a **range-repair rule**, not a selection trigger: it fires only when
`CAB_EN_XLR_LPF` is currently out of range (`>= 100`, i.e. an unset/0xFF
sentinel) and it derives the default from the amp and cab values. It writes
XRAM `0x2E2B`; it does not call, enable or queue anything.

**Consequence for a user slot.** The test is `cab_type < 25`, which is *not*
the factory-count boundary (22) and not a `22..31` user range. If the cab
value were the display index with USER 1..10 at `0..9`, or an internal index
with USER 1..10 at `34..43`, then `25` is not a USER boundary at all. Whatever
the encoding is, the firmware treats values `< 25` as "real cabinet" for this
one flag and values `>= 25` as "no cabinet LPF". **No special case for USER
slots exists in this image** (see §6 for what that implies).

---

## 3. Q2 — what starts the `0x1483` staging / stream

### 3.1 Record layout (corrected and now with a producer)

The record is parameterised by the generic pointer in IRAM `0x45/0x46`. With
base `0x1483`:

| field | XRAM | proven use |
|---|---:|---|
| payload ring (64 B) | `0x1483`+`0x00..0x3F` | enqueue writes, drain reads |
| fill count | `0x14C3` | enqueue `++`, drain `--`, init `=0` |
| write index | `0x14C4` | enqueue `++ & 0x3F` |
| read index | `0x14C5` | drain `++ & 0x3F` |
| status flags | `0x14C6` | `ORL #2` / `ANL #FD` |
| running XOR of payload | `0x14C7` | enqueue `XRL` |
| ring-empty flag | `0x14C8` | drain sets `1` when count reaches 0 |

(The archive previously documented `+0x40..+0x45` relative to `0x1483`
without `0x14C4`/`0x14C7`; those two cells are added here.)

### 3.2 Producer of `0x14C3` — **found**

Bank 14 `0xCE62` (byte-identical mirror at bank 15 `0xC435`). It is the
generic "append one byte to the block" primitive; the byte arrives in `R7`.

```
CE68: e5 46 24 40 ... E0 64 3F   ; wait while count == 0x3F (ring full)
CEA6: ... base+0x44 ^= byte      ; 0x14C7 running XOR
CEBA: ... base+0x41 -> DPTR      ; 0x14C4 write index
CECF: ee F0                      ; payload[index] = byte
CED1: 74 83 65 46 70 04 74 14 65 45 70 40
                                 ; if (0x45,0x46) == (0x14,0x83):
CEDD: base+0x41 ++ ; & 0x3F
CEFA: 53 e8 ef   ANL E8h,#EFh
CEFD: base+0x40 ++              ; 0x14C3++
CF08: e0 04 f0   (bytes CEFD..CF0A)  <-- the count increment
CF0B: 43 e8 10   ORL E8h,#10h
```

The special-case branch is **hard-coded for base `0x1483`** and is the only
code anywhere that increments `0x14C3`. There is a second special case for
base `0x081C` (`0xCF1D`–`0xCF5C`) and a generic third path (`0xCF6E`), so
`0x1483` is one of three ring records served by the same primitive.

**This resolves the earlier "producer of `0x1483` is not proven" note for the
count/queue mechanism**: the queue is filled one byte per call, not by a bulk
64-byte copy, which is why no `MOV DPTR,#1483` exists.

### 3.3 Record initialiser

Bank 15 `0xB150`–`0xB1AC` (mirror bank 14 `0xB43B`–`0xB47E`) zeroes the
record, including:

```
B150: base+0xF4 = 0
B15D: base+0x41 = 0      ; write index
B16A: base+0x42 = 0      ; read index
B177: base+0x45 = 1      ; 0x14C8 "empty"
B185: base+0x49 = 1
B1A0: base+0x40 = 0      ; 0x14C3 count = 0
```

### 3.4 Drain (the only consumer)

Bank 15 `0xD7D9` (mirror bank 14 `0xDE32`):

```
D7D9: 90 14 c3  MOV DPTR,#14C3 ; A=count ; JZ D834
D7E0: 90 27 05  MOV DPTR,#2705 ; len-1
D7E6: 90 27 04  MOV DPTR,#2704 ; produced
D7F0: 90 14 c5  ; read index -> R7 ; INC ; store back
D7F7: 74 83 2F ... 34 14   ; source = 0x1483 + R7
D803: 90 27 04 ... 34 26   ; dest   = 0x2603 + 3 + (0x2704)
D824: count--              ; 0x14C3--
```

### 3.5 Staging buffer and byte-stream ISR

* staging buffer base **`0x2603`**, first payload byte at `0x2603+3`
  (`0x2606`); fill counter `0x2704`.
* ISR at bank 0 `0x2F1A` (identical bytes in all 16 banks):
  ```
  2F32: e5 19  MOV A,19h
  2F34: 60 55  JZ 2F8B          ; 0x19 == 0 -> receive
  2F36: 90 27 04 ...            ; transmit length = 0x2704
  2F3B: 90 24 fd ...            ; send cursor = 0x24FD
  2F46: 74 03 2E ... 34 26      ; source = 0x2603 + cursor
  2F51: 90 d0 70 F0             ; write to DSP data port 0xD070
  2F59: 74 f5 ...               ; terminator 0xF5
  ```
* transmit start sets the flag: bank 15 `0xD53A`–`0xD542`
  ```
  D53A: 74 ff      MOV A,#FFh
  D53C: 90 26 01   MOV DPTR,#2601h
  D53F: f0         MOVX @DPTR,A
  D540: a3         INC DPTR
  D541: f0         MOVX @DPTR,A     ; 0x2601/0x2602 = 0xFFFF
  D542: 75 19 01   MOV 19h,#01h     ; transmit
  ```
  (mirror bank 14 `0xDAB7`).

### 3.6 The only data source that is actually streamed

Inside the same function (`0xD51B`), the transmit loop reads **code space**
`0x3666 + (0x2601<<8|0x2602)` with `MOVC` (`0xD5D5`) and stops at `0x7FF8`.
`0xD51B` has exactly **one** caller: bank 15 `0xCF6D`, inside the DSP setup
block `0xCF08..0xCF9C` (which also calls `0xE4A5`, `0xE923`, `0xB550`). The
setup block itself is called from `0xE8FA`. In other words, this is the
**DSP boot / block download**, not a parameter action.

### 3.7 What feeds the ring (the DSP command builder)

Bank 14 `0xD986`–`0xDA5E` builds a packet by repeated enqueue calls:

```
D99B: R7=F0 ; LCALL CE62      ; 0xF0
D9AD: R7=00 ; LCALL CE62
D9B1: R7=00 ; LCALL CE62
D9B6: R7=10 ; LCALL CE62      ; 0x10
D9BB: LCALL E241              ; next byte from the record's read pointer
D9E7: LCALL CE55              ; enqueue that byte
...                            (four payload bytes, then)
DA30: R7=02 ; LCALL CE62      ; 0x02
```

`0xCE55` enqueues the byte stored in `base+0xE1`; `0xE241` returns bytes from
the record's own read stream (`base+0x4B`, `base+0x50`, `base+0xD3`). So the
ring carries **DSP command/response frames**, not a cab record.

### 3.8 Answer to "does setting CAB_TYPE start it?"

No. Exhaustive checks (script 3):

* no `MOV DPTR,#14C3 ; MOV A,#imm ; MOVX @DPTR,A` anywhere — the only
  literal store to `0x14C3` is the reset-to-0 at `0xB1A0`;
* no literal store to `0x2704`, `0x2705` or `0x24FD`;
* `MOV 19h,#01` occurs exactly twice — `0xD542` and `0xDAB7`, both in the
  transmit-start / DSP-setup sequence (the flag also has two non-literal
  writers, `b14:0xDB0A` and `b15:0xD58F`, which copy bit 0 of the DSP status
  port `0xD070` into it — handshake, not start);
* `0x14C3` is incremented only in the enqueue's `base == 0x1483` branch
  (`0xCF08` / `0xC4D0`);
* the enqueue's callers are `b14:0xD99D/D9AE/D9B3/D9B8/DA32` (packet builder),
  `b14:0xD0FE`, `b14:0xE5DC..E60F`, `b04:0xCDCF`, `b15:0xC6D1`, `b15:0xCE23..`,
  `b15:0xE3EB..` — all in the UI-driver / DSP-driver banks, none in the
  parameter setter;
* the parameter setter (`b09 0xE000`) contains no call to anything in banks
  14/15 and no reference to `0x1483`, `0x14C3` or `0x19`.

The two sub-graphs are disjoint in this image.

### 3.9 Interface with the (separate) commit / store path

A parallel analysis in this worktree (`04_analysis_scripts/agent_gsp73_commit.py`
and `05_evidence/agent_gsp73_*.tsv`, *not* this report's work) proves the host
command that commits a user cab:

```
host SysEx 0x73 -> bank 3 0xEC05 dispatch -> case 0xED02
                -> bank 0 0xDD2C sub-opcode dispatch
                -> sub-opcode 0x30 -> bank 0 0xDE60  (expects: 0x01, cabIdx, flag)
                -> 0x04FD (MOV DPTR,#9D8D ; LJMP 0x033A = bank-10 dispatcher)
                -> bank 10 0x9D8D .. 0xA0D0  (flash store, space 0xE5/0xE6)
```

I re-checked only the **interface point** from this side: the byte range
`b10:0x9D8D..0xA0D0` contains **no** reference to `0x1483`, `0x14C3`,
`0x2603`, `0x2704`, `0x2D94`, and no `MOV 19h,#…`. So the commit path

* is driven by an explicit host packet with a cab index — **not** by a
  `CAB_TYPE` parameter write, and
* does not itself start the `0x1483` ring or the DSP byte stream.

Combined with §3.8 this suggests the user-cab IR reaches the DSP at the
**next preset load / DSP download**, not at the moment the cab is selected
(inferred — the reload path is not traced here).

---

## 4. Q3 — display table, `CAB_TYPE` value, DSP selection

### 4.1 The tables that exist

| table | bank:addr | entries | contents |
|---|---|---:|---|
| factory, short labels | 5:`0x6FED` | 22 | `CHAMP 1X8` … `DIGI VNTG 4X12` |
| factory, long labels | 5:`0x7035` | 22 | `CHAMP 1X8` … `DIGITECH VINTAGE 4X12` (has `DELUXE REVERB 1X12`) |
| USER labels | 5:`0x7021` | 10 | `USER 1` … `USER 10` |
| contiguous view | 5:`0x7021` | **32** | the 10 USER labels **followed immediately** by the 22 long-label factory pointers at `0x7035` |
| internal model names | 11:`0xEC25` | **44** | `DIGI STONER`, `DIGI DARKMETAL`, … `DIGISPKR`, `DIRECT`, `USER 1` … `USER 10` |

The `0x7021` "32-entry table" in the handoff is therefore real as a
*contiguous 32-pointer run*, but the firmware's own references treat the USER
block (`0x7021`) and the long factory block (`0x7035`) as two separate lists.

### 4.2 How the menu names the cab list

The bank-5 UI script uses `09 6B <u16be table>`; the two cab-list sites are:

```
b05:707D  09 6b 6f ed 2d 4a 08 09 29 08 ff 65 82 47 94 09 6b 70 35 2d ...
          ^^^^^^^^ table 0x6FED                      ^^^^^^^^ table 0x7035
b05:6837  09 6b 6f ed ...        (short list)
b05:6846  09 6b 70 35 ...        (long list)
```

No `09 6B 70 21` exists, so the 10-entry USER label block is **not** opened by
this opcode anywhere in bank 5. How the USER sub-menu is selected is **not
demonstrated** (it is either a different opcode or a computed table base).

### 4.3 `CAB_TYPE` ↔ display index

No mapping table was found. A scan for a 24/32/36/40/44-byte table whose values
are all `<= 0x2B` and which contains `0x22..0x2B` (the signature a
"display-index → internal-index" map with USER at 34..43 would have) returns
only bank 4 `0xC591`–`0xC66D`, which is a linear 0…127 / 127…0 math ramp, and
bank 13 `0xD654`–`0xD89F`, which is a set of `{08 15 1A v}` / `{08 15 16 v}`
4-byte value-range lists — neither is a cab map.

So the relationship between the 32-entry display order and the `CAB_TYPE`
byte is **not a simple index** and is **not demonstrated** here. What *is*
demonstrated is that the cab value is a single byte in the parameter block and
is only ever compared to `0x19`.

### 4.4 What is sent to the DSP, and where

* Bulk DSP download: code space `0x3666 + counter` → `0xD070`, length counted
  by `0x2601/0x2602`, started by `0xD51B` (single caller `0xCF6D`, DSP setup).
* Byte stream/commands: ring `0x1483` → `0x2603+3+0x2704` → ISR `0x2F1A` →
  `0xD070`, terminated by `0xF5`.
* **No cab-derived value reaches either path in the analysed code.** The only
  cab-derived byte written anywhere is `CAB_EN_XLR_LPF` at XRAM `0x2E2B`
  (`b00:CF76`/`CF7F`), which is a parameter byte, not a DSP write.

Open detail (not demonstrated): the drain writes payload at `0x2603+3+n`
while the ISR counts from `0x2603` with length `0x2704`. If `0x2704` counts
payload only, the 3-byte header at `0x2603..0x2605` must be pre-seeded by a
writer that this scan did not find, or `0x2704` is expected to be seeded to 3
by the store/commit code. Recorded, not resolved.

---

## 5. Q4 — the three things, kept separate

**(a) Selection / UI mapping — proven.**
The menu script selects a name table (`09 6B <ptr>`, bank 5 `0x6837`,
`0x6846`, `0x707D`, `0x708C`); a descriptor record in bank 9
(`0x6571`, `0x6582`) carries the parameter number `0x1667` at `+9/+10`; the
accessor at bank 9 `0xDFE5`/`0xE000` converts it to index 22 and stores the
chosen value at `0x2D94`.

**(b) Staging / stream start — proven mechanics, disproven link to (a).**
Producer `b14:CE62`/`b15:C435` (count `0x14C3` at `0xCF08`/`0xC4D0`), drain
`b15:D7D9`, staging `0x2603`, ISR `b0:2F1A`, transmit enable `b15:D542`.
The only cab-value consumer in the whole image is the LPF rule at
`b00:CF6D`/`0xD71C`; it cannot reach any of the above.

**(c) Store read — out of scope here.** A parallel analysis in this worktree
(`agent_gsp73_commit.py`) proves the host `0x73`/sub-`0x30` commit chain into
the bank-10 flash store (`0x9D8D`); this report only re-checked that the store
routine does not touch `0x1483`/`0x14C3`/`0x19`/`0x2D94`. The read-back of that
store (which is where a USER-slot-specific action would most plausibly live)
remains with the store-path work.

---

## 6. Proven / inferred / not demonstrated

### Proven (byte-level, reproducible with the four scripts)

1. `CAB_TYPE` = parameter index 22 = XRAM cell `0x2D94` = parameter number
   `0x1667`; value array base `0x2D7E`, length 176, cleared at `b00:CD09`.
2. The UI write path is generic: id−`0x1651` → bounds `< 0xB0` → store at
   `0x2D7E+index` (`b09:E01F..E04E`); there is no `index == 22` test anywhere
   (`B4 16` occurs once, in data).
3. The only two references to `0x2D94` are `b00:CF6D` and `b00:D71C`, both the
   `CAB_EN_XLR_LPF` derivation, gated on `CAB_EN_XLR_LPF >= 100`, comparing
   the cab value with `0x19` (25) and the amp value with `0x34`/`0x35`.
4. The `0x1483` record fields are `0x14C3` count, `0x14C4` write index,
   `0x14C5` read index, `0x14C6` flags, `0x14C7` checksum, `0x14C8` empty.
5. `0x14C3` is incremented only by the enqueue primitive at `b14:CEFD..CF0A`
   (mirror `b15:C4D0`), in a branch hard-coded for base `0x1483`; initialised
   to 0 at `b15:B1A0`; decremented by the drain `b15:D7D9`.
6. `IRAM 0x19 = 1` is written only at `b15:D542` and `b14:DAB7`; `0xD51B` has
   exactly one caller (`b15:CF6D`) and streams code space `0x3666+`.
7. No literal store of a length exists for `0x14C3`, `0x2704`, `0x2705` or
   `0x24FD`.
8. Cabinet name tables: bank 5 `0x6FED` (22 short), `0x7035` (22 long),
   `0x7021` (10 USER labels, contiguous with `0x7035` to form a 32-pointer
   run), bank 11 `0xEC25` (44 internal names).
9. Menu script opcode `09 6B <u16be>` selects `0x6FED` / `0x7035` at
   `b05:6837`, `0x6846`, `0x707D`, `0x708C`.
10. The user-cab commit/store routine `b10:0x9D8D..0xA0D0` contains no
    reference to `0x1483`, `0x14C3`, `0x2603`, `0x2704`, `0x2D94`, and no
    `MOV 19h,#…`.

### Inferred (consistent, not proven)

* `b00:CF55..CF82` / `0xD704..D731` is a parameter **sanitiser** run after a
  preset load (the `>= 100` gate and the adjacent clamps of `EFF_TYPE`/
  `EFF_PARAM4`/`EFF_DryLvl` at `0xCF23`/`0xCF3F` support this).
* `b15:CF08..CF9C` is the DSP **power-on setup** (it also calls the record
  init `0xE4A5`, the stream-complete `0xE923` and the two-chip status read
  `0xB550`).
* Amp values `0x34`/`0x35` are two special amp models that suppress the XLR
  cab LPF; their identities need the amp table audit.
* The `09 6B` list opcode pairs `0x6FED` with the *short* labels and `0x7035`
  with the *long* labels, i.e. two display variants of the same 22 factory
  cabs.

### Not demonstrated

* Any code that specifically recognises a **USER slot** (no `>=22`, no
  `22..31`, no `>= 0x2C` test on `0x2D94`).
* Any link from the `CAB_TYPE` write to `0x1483`, `0x14C3`, `IRAM 0x19`, the
  staging buffer, or `0xD070`.
* A display-index → internal-index (32 → 44) mapping table.
* How the 10-entry USER label block at `0x7021` is opened by the menu.
* The consumer that seeds `0x2704`/the 3-byte header at `0x2603`.
* Any cab-derived value written to the DSP data port.
* Whether the DSP/8051 re-reads the stored cab at the next preset load (the
  mechanism that would make a committed USER cab audible).
* The store (flash) read-back path — out of scope, handled by the store-path
  analysis.

---

## 7. Address index

| address | what |
|---|---|
| bank 8 `0xE8EC` | 176 × u16be parameter-name pointers |
| bank 8 `0xDFB1` | `CAB_TYPE` string |
| XRAM `0x2D7E` | parameter value array (176 B) |
| XRAM `0x2D91` / `0x2D94` | `AMP_TYPE` / `CAB_TYPE` value cells |
| XRAM `0x2E2B` | `CAB_EN_XLR_LPF` value cell (derived by `b00:CF82`) |
| bank 9 `0xE000` | generic parameter setter (id−0x1651, bound 0xB0) |
| bank 9 `0x6571`, `0x6582` | 17-byte `CAB_TYPE` descriptors (id `0x1667` at +9) |
| bank 5 `0x6FED` / `0x7035` / `0x7021` | factory short / factory long / USER label tables |
| bank 5 `0x6837`, `0x6846`, `0x707D`, `0x708C` | `09 6B <table>` script sites |
| bank 11 `0xEC25` | 44 internal model-name pointers |
| bank 14 `0xCE62` (mirror bank 15 `0xC435`) | enqueue primitive; `0x14C3++` at `0xCEFD`/`0xC4D0` |
| bank 15 `0xB1A0` | record init: `0x14C3 = 0` |
| bank 15 `0xD7D9` (mirror bank 14 `0xDE32`) | drain ring → `0x2603+3+0x2704` |
| bank 0 `0x2F1A` | DSP byte-stream ISR, flag `IRAM 0x19` |
| bank 15 `0xD51B` (mirror bank 14 `0xDA82`) | transmit start: `0x2601/2=FFFF`, `0x19=1` |
| bank 15 `0xCF6D` | only caller of `0xD51B` (DSP setup) |
| bank 15 `0x3666` | code-space block streamed by `0xD51B` |
| bank 0 `0xCF6D` / `0xD71C` | only readers of `0x2D94` (XLR-LPF rule) |

## 8. Reproduce

```powershell
python 04_analysis_scripts\agent_gspcab_param_store.py
python 04_analysis_scripts\agent_gspcab_cab_ui.py
python 04_analysis_scripts\agent_gspcab_stage_path.py
python 04_analysis_scripts\agent_gspcab_callgraph.py
```

All four default to `%TEMP%\opencode\c63_flat.bin` and accept `--flat PATH`.
Captured outputs: `05_evidence\agent_gspcab_*.log`.
