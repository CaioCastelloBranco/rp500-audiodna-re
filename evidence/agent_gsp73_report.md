# GSP1101 user-cab commit and store path — the `0x73` / `0x7A` receiver is in the image

**Date:** 2026-12-01
**Image:** GSP1101 C63, corrected flat extraction `%TEMP%\opencode\c63_flat.bin`
(bank *k* at `k·0x10000 + addr`). Comparison images: `gsp1101_v11.bin`,
`gsp1101_v20.bin`, `c48_fw.bin` (bodies at `k·0x10008`, re-flattened here).
**Tools:** `d51.py` (byte-level), Ghidra 12.2 headless, private project
`%TEMP%\opencode\agent_gsp73_proj` (the shared `ghidra_proj` / `ghidra_proj122`
were not opened). Nothing was flashed.

> **Parent note (2026-12-01).** Re-verified here: the bank-3 `0xEC05` table
> (31 cases), `0x7A -> 0xEC96 -> 0xF859`, `0x73 -> 0xED02 -> 0x07E5 ->
> 0xDD2C -> 0xDE60`, and the `0x7A` address/space parsing. The `0x5000` copy
> size, the bank-2 store primitive and the "no playback link" result are
> agent-traced, not all re-verified; see `2026-12-01_gsp_receiver.md`.

---

## 0. Bottom line

The earlier conclusion — *"no `0x7A`/`0x73` receiver has been located in either
8051 image"* (`gsp1101_to_rp500_feasibility.md` §11.7) — is **wrong for the
GSP1101**. Both receivers are present in C63 and are now mapped end to end:

```
host 0x73  ->  bank3 0xEC05   dispatch table (?C?CCASE, entries <hi><lo><id>)
           ->  case 0xED02    LCALL 0x07E5  (thunk MOV DPTR,#DD2C / LJMP 027C)
           ->  bank0 0xDD2C   sub-opcode switch on payload byte 0
           ->  0x30           bank0 0xDE60 : expect 0x01, take cabIdx, take flag
           ->  bank10 0x9D8D  commit: if flag != 0, refresh space 0xE6 and copy
                              0xE5 -> 0xE6 (20 KB); if flag == 1 also re-init the
                              record directory and hard reset

host 0x7A  ->  bank3 0xEC05, case 0xEC96 -> LCALL 0xF859
           ->  addr32 -> XRAM 0x147F..0x1482, len16 -> XRAM 0x0008..0x000B
           ->  per byte: write to space (0xE0 | addr[1]) at addr[3:2]
                          via 0x045B -> bank15 0xD9C2 -> pointer XRAM 0x3276
               then read back via 0x04A9 -> bank15 0xE6F8 -> pointer XRAM 0x3263
               and compare (write-then-verify); mismatch -> status 0x0C
```

`0x7A` writes the **working** user-cab space `0xE5` (= `0xE0|0x05`, the host's
`0x05xxxx`); `0x73` copies it to the **committed** space `0xE6`. The block pump
`0x1483 -> 0x2603` is *not* part of this path (see §6).

---

## 1. Why the old negative looked right, and the search criteria used here

The old evidence was: "a byte scan of bank 15 of `gsp1101_vC20` and `rp500_v20`
for `MOV A,#7Ah` / `#73h` clusters produced only unrelated sites". That search
could not succeed, for four structural reasons:

1. **The dispatch itself never compares an immediate.** The command byte is the
   switch variable of a `switch` statement, dispatched by the C51 runtime
   helper `?C?CCASE`; the message ids live as *data* in an inline table. The
   only literal compares are a pre-check for `0x73`/`0x74`, and those are in
   **bank 3** (`0xEBBF`), not bank 15.
2. **The table entry layout is `<handler_hi> <handler_lo> <case_value>`**, i.e.
   the id is the *third* byte of each entry, not the first. A scan for the id
   byte finds it 2 bytes out of phase with the entry grid.
3. **The table is not in bank 15.** In C63 it is in bank 3 (`0xEC05`); in
   v11/v20 it is in bank 0. A bank-15-only scan misses it.
4. **`0x73` is a multi-sub-opcode command.** Its payload byte 0 selects a
   sub-handler (`0x01/0x02/0x05/0x10/0x30`); the literal `0x30` that starts the
   user-cab commit is compared with an `ADD`-chain, never with `CJNE A,#30h`.

The search actually used here was therefore structural, not literal:

* find every `?C?CCASE`-shaped inline table (runs of ≥8 three-byte entries with
  strictly ascending case values and in-bank handler addresses);
* resolve each entry through the banked far-call thunk table
  (`MOV DPTR,#t ; LJMP 0x027C+0x13k`, where `0x0200+8k = MOV P1,#0xF0|k ; RET`)
  to a concrete `(bank, offset)`;
* validate the resolution against a message whose semantics are known
  independently (`0x39` MOVE_PRESET → `bank0 0xD870`, whose body reads
  `srcBank, srcIdx, dstBank, dstIdx` and tests the bank code against 1/4);
* only then read the `0x73` and `0x7A` bodies.

Two scripts implement this (`agent_gsp73_scan_tables.py`,
`agent_gsp73_dispatch.py`); they find the table without any alignment hint and
agree with the hand walk-through.

> **Correction to an earlier note.** The RP500 table is at **bank 7 `0x698D`**,
> not `0x699E`. `0x699E` is 0x11 bytes past the table start, i.e. 2 bytes off
> the 3-byte grid, so the previously published "id → handler" list is a
> diagonal slice. The real first entry is `69 EE 01` = id `0x01` → `0x69EE`,
> and ids `0x01/0x02/0x08/0x09/0x10` (handshake, config, globals) exist — which
> a dispatch table must have. Under the corrected parse the RP500's `0x7A`
> entry is `6A44` → `0x9192`, not "unsupported".

---

## 2. The dispatcher (proved)

### 2.1 The table in C63

`bank3 0xEC05`, 31 entries, terminator `00 00 ED 28` (default `0xED28`):

```
EC05: ec cd 01   ed 20 02   ec fd 08   ed 20 09   ed 11 10   ec b4 11
EC17: ed 16 18   ec be 19   ec c3 1b   ec b9 20   ec f3 21   ed 20 22
EC29: ec f8 28   ec 6c 29   ed 07 2a   ec 9b 2b   ec a5 2c   ec aa 2d
EC3B: ec af 39   ed 0c 3a   ec ee 40   ec 66 41   ed 20 51   ec c8 55
EC4D: ec 72 71   ec a0 72   ed 02 73   ec 90 74   ec 96 7a   ed 20 7e
EC5F: ed 20 7f   00 00 ed 28
```

Entry = `<handler_hi> <handler_lo> <case_value>`; `?C?CCASE` compares byte 2
with the switch variable and jumps to bytes 0-1. In this image the helper is
**bank3 `0x1B27`** (byte-identical to the RP500's `bank7 0x17F9`:
`D0 83 D0 82 F8 E4 93 70 12 …`), and the switch is entered at

```
bank3 0xEC02: 12 1b 27   LCALL 1B27h      ; ?C?CCASE
bank3 0xEC05:            ; the table starts at the return address
```

Immediately *before* the switch the same routine special-cases the two
"service" messages with literal compares on the command byte
(`bank3 0xEBAD`, command read from XRAM `(0x45:0x46)+0x4D`):

```
EBBA: 64 74   XRL A,#74h
EBBC: 60 32   JZ  EBF0
EBBE: EF      MOV A,R7
EBBF: 64 73   XRL A,#73h
EBC1: 60 2D   JZ  EBF0          ; 0x73 / 0x74 bypass the 0x5333/0x3541 checks
```

So a literal `XRL A,#73h` *does* exist in C63 — in **bank 3**, not bank 15.
That is the second reason the old bank-15 scan missed it.

| id | case | resolved handler | note |
|---:|---|---|---|
| `0x01` | `ECCD` | bank 3 `ECCD` | handshake (per the host protocol) |
| `0x39` | `ECAF` | bank 0 `D870` via thunk `07A3` | **MOVE_PRESET** (validation) |
| `0x55` | `ECC8` | bank 0 `E397` via thunk `07C1` | 15-byte record table download, C48+ |
| **`0x73`** | `ED02` | **bank 0 `DD2C`** via thunk `07E5` | sub-opcode command |
| `0x74` | `EC90` | bank 0 `FCE0` via thunk `0785` | |
| **`0x7A`** | `EC96` | **bank 3 `F859`** (direct) | block write |
| `0x7E`,`0x7F` | `ED20` | bank 3 `ED20` | "reply status 0xFF" (NACK) |

### 2.2 The far-call that resolves `0x73`

```
bank3 0x07E5: 90 dd 2c   MOV DPTR,#DD2Ch
bank3 0x07E8: 02 02 7c   LJMP 027Ch            ; dispatcher k = 0
bank0 0x027C: E5 90 54 0F C4 03 C0 E0 74 02 C0 E0 C0 82 C0 83 02 02 00
bank0 0x0200: 75 90 f0 22   MOV P1,#F0h ; RET  ; k = 0  -> bank 0
bank0 0x0278: 75 90 ff 22   MOV P1,#FFh ; RET  ; k = 15 -> bank 15
```

So `LJMP 0x027C` runs the target in **bank 0**; `LJMP 0x0399` (used e.g. by
`0x045B`/`0x04A9`) runs it in **bank 15**. The mapping was validated with
MOVE_PRESET (`0x39`): the target must be `bank0 0xD870` (bank 15 `0xD870` is
unrelated code), and `bank0 0xD870` is byte-for-byte a `srcBank/srcIdx/
dstBank/dstIdx` parser that rejects any destination bank other than 1 or 4.

### 2.3 Message ids per image

| image | table | `0x7A` | `0x73` handler | `0x73` sub-opcodes |
|---|---|---|---|---|
| `gsp1101_v11` | bank 0 `0x689A` (29 ids) | — | `0x6986` → bank 0 `0x8B75` | `02, 10, 01` |
| `gsp1101_v20` | bank 0 `0x79D5` (29 ids) | — | `0x7AC1` → bank 0 `0xA216` | `02, 10, 01` |
| `c48_fw` | bank 3 `0xEBF5` (31 ids) | `0xEC86` → bank 3 `0xFA38` | `0xECF2` → thunk `078B` → bank 0 `0xDE91` | `02, 05, 10, 01` |
| **`c63`** | **bank 3 `0xEC05` (31 ids)** | **`0xEC96` → bank 3 `0xF859`** | **`0xED02` → thunk `07E5` → bank 0 `0xDD2C`** | **`02, 05, 10, 30, 01`** |

Only C63 has the `0x30` sub-opcode *and* the two-space (`0xE5`/`0xE6`) cab
store. C48 already ships a `0x7A` block write and a `0x55` command, but its
`0x7A` handler has no `0xE5`/`0xE6` space setup at all; v11/v20 have neither
command.

### 2.4 Reply mapping (why the host sees `0x7E`)

```
bank15 0xEBA7 (called as 0x0461):
    15 49 a8 49 a6 07 a8 49 e6   push R7
    B4 FE 04    CJNE A,#FEh,+4     ; status == 0xFE ?
    7F 7E       MOV  R7,#7Eh       ; yes -> ACK
    80 02       SJMP +2
    7F 7F       MOV  R7,#7Fh       ; no  -> NACK
    ...         LCALL C58E         ; send
```
Handlers return `0xFE` for success, so the host sees `0x7E`. The dispatcher
common tail (`bank3 0xED19/0xED3A`) does `CPL A ; JZ` — a handler that returns
`0xFF` sends **no** second status, which is how the `0x73/0x30` path answers
with exactly one `0x7E` (sent early, see §3.4).

---

## 3. `0x73`: the commit

### 3.1 Case

```
bank3 0xED02: 12 07 e5   LCALL 07E5h      ; -> bank0 0xDD2C
bank3 0xED05: 80 12      SJMP  ED19       ; store R7 in XRAM 0x36CE, maybe reply
```

### 3.2 Sub-opcode switch at `bank0 0xDD2C`

```
DD2C: 90 33 93   MOV DPTR,#3393h
DD2F: 74 08      MOV A,#08h
DD31: F0         MOVX @DPTR,A
DD32: A3         INC DPTR
DD33: E4         CLR A
DD34: F0         MOVX @DPTR,A          ; XRAM 0x3393/0x3394 = 0x0008
DD35: 12 04 31   LCALL 0431            ; R7 = next payload byte
DD38: 90 33 8C   MOV DPTR,#338Ch
DD3B: EF         MOV A,R7
DD3C: F0         MOVX @DPTR,A          ; save byte 0 at 0x338C
DD3D: 24 FE      ADD A,#FEh
DD3F: 70 03      JNZ  DD44
DD41: 02 DE 3E   LJMP DE3E             ; byte 0 == 0x02
DD44: 24 FD      ADD A,#FDh
DD46: 70 03      JNZ  DD4B
DD48: 02 DE 57   LJMP DE57             ; byte 0 == 0x05
DD4B: 24 F5      ADD A,#F5h
DD4D: 70 03      JNZ  DD52
DD4F: 02 DE 54   LJMP DE54             ; byte 0 == 0x10
DD52: 24 E0      ADD A,#E0h
DD54: 70 03      JNZ  DD59
DD56: 02 DE 60   LJMP DE60             ; byte 0 == 0x30   <-- user-cab commit
DD59: 24 2F      ADD A,#2Fh
DD5B: 60 03      JZ   DD60
DD5D: 02 DE 86   LJMP DE86             ; byte 0 == 0x01, else default
```

Decoded (the `ADD` chain is a running accumulator; see
`agent_gsp73_commit.py`):

```
payload byte 0x02 -> 0xDE3E
payload byte 0x05 -> 0xDE57
payload byte 0x10 -> 0xDE54
payload byte 0x30 -> 0xDE60     <-- commit
payload byte 0x01 -> 0xDD60
default           -> 0xDE86     (returns 0 -> host gets 0x7F)
```

### 3.3 The `30 01 <cabIdx> <flag>` body

```
DE60: 12 04 31   LCALL 0431            ; byte 1
DE63: 90 33 8C   MOV DPTR,#338Ch
DE66: EF         MOV A,R7
DE67: F0         MOVX @DPTR,A
DE68: 64 01      XRL A,#01h
DE6A: 60 03      JZ   DE6F
DE6C: 7F 00      MOV R7,#00h
DE6E: 22         RET                   ; byte 1 != 0x01 -> NACK
DE6F: 12 04 31   LCALL 0431            ; byte 2 = cabIdx (1..10)
DE72: 90 33 8C   MOV DPTR,#338Ch
DE75: EF         MOV A,R7
DE76: F0         MOVX @DPTR,A          ; store at 0x338C
DE77: 12 04 31   LCALL 0431            ; byte 3 = flag
DE7A: AD 07      MOV R5,07h            ; R5 = flag
DE7C: 90 33 8C   MOV DPTR,#338Ch
DE7F: E0         MOVX A,@DPTR
DE80: FF         MOV R7,A              ; R7 = cabIdx
DE81: 12 04 FD   LCALL 04FD            ; -> thunk 0x9D8D / LJMP 033Ah = bank 10
DE84: 80 03      SJMP DE89
DE86: 7F 00      MOV R7,#00h
DE88: 22         RET
DE89: 7F FF      MOV R7,#0FFh
DE8B: 22         RET                   ; success: no extra status (the 0x7E was already sent)
```

So the slot index and the flag are **payload bytes 2 and 3**, passed as
`R7 = cabIdx` and `R5 = flag` to the commit. The `30 01` prefix is a fixed
sub-command header. This matches the host-side message from
`JUserCabUpdater vC59` (`0x73` body `30 01 <cabIdx> <flag>`) exactly.

Thunk: `bank10 0x04FD = 90 9D 8D 02 03 3A` → dispatcher k = 10 → bank 10
offset `0x9D8D` (same bank, no bank switch).

### 3.4 The commit body `bank10 0x9D8D`

Ghidra decompilation (private project) plus the raw bytes:

```
9D8D: push flag (R5), push cabIdx (R7), reserve 3 scratch bytes
9D9F: R7 = FE ; LCALL 0461           ; send 0x7E ACK *before* the flash work
9DA4: R6:R7 = 0x5CE5 ; LCALL 046D    ; read a status entry from the bank-9 DB
9DAB: if (value != 0)  sel = 0x5CF2  else sel = 0x6571
9DAF: R5 = cabIdx + 0x1A ; R4 = carry
9DD1: LCALL 05C3(sel, cabIdx+0x1A)   ; thunk 0x05C3 -> bank9 0xF5BD
```

then the payload is finished and the volatile image is committed:

```
9FF0: if (flag == 0) goto A047        ; "temporary cabinet": nothing is committed
9FF3: 0455(0x1A,0x77,0xFF,0,0)        ; report
A000: R7 = 0xE6 ; LCALL 04C1          ; refresh the committed space
A005: XRAM 0x41:0x42 = 0x0000         ; 16-bit block offset
A00A: while (0x41 < 0x50):            ; 0x50 * 0x100 = 0x5000 = 20 KB
A011:    40h = 0xE5                   ; source space
A014:    04A9(R1:R2=0x1F71, R3=1, R4:R5=0x0020)   ; read 0x20 B 0xE5 -> XRAM 0x1F71
A021:    40h = 0xE6                   ; destination space
A024:    045B(R1:R2=0x1F71, R3=1, R7=0)           ; write 0x20 B XRAM 0x1F71 -> 0xE6
A03A:    0x41:0x42 += 0x20
A047: if (flag != 1) { bank15 0xE3A1(0xC4,0xCD,0,0,1) ; return }
A060: XRAM 0x1602..0x1604 = 6A 01 81
A095: LCALL 10AF                      ; thunk -> bank15 0xA65C (write config record)
A098: if error -> print and hang
A0AA: LCALL A0D0(1)                   ; re-initialise the user-data record directory
A0AF: XRAM 0x327A &= 0xFE ; EXTMEM 0xE000 = same
A0BA: XRAM 0x327A = 0xC4   ; EXTMEM 0xE000 = 0xC4
A0C4: CLR EA
A0C6: LCALL 20B0
```

`bank10 0x20B0 = C2 AF 75 90 FF 02 00 00` → `CLR EA ; MOV P1,#0FFh ;
LJMP 0000h` — a hard reset. So the "store cabinet" commit ends with a reboot;
`flag == 0` ("temporary cabinet") copies nothing and returns; any other flag
copies but does not reboot.

`FUN_CODE_a0d0(1)` (bank 10) writes the record-type signatures of the
user-data area (`FB D5 8E`, `FB D5 90`, `F7 5A 98`, `F6 97 AF`, … into XRAM
`0x1842` and `0x35B6`) — i.e. it (re)builds the directory that the record
allocator (`bank0 0xF025`) walks at `0x07E7 + 8·slot`.

---

## 4. `0x7A`: the data path

### 4.1 Address and length

```
bank3 F859: 12 04 31   LCALL 0431      ; addr[31:24] -> XRAM 0x147F
            ...
F861..F878:                            ; addr[23:16] -> 0x1480
                                       ; addr[15:8]  -> 0x1481
                                       ; addr[7:0]   -> 0x1482
F879: 90 00 08   MOV DPTR,#0008h
F87C: 12 1A 9A   LCALL 1A9A            ; store 4 inline zeros at 0x0008..0x000B
F883: 12 04 31   LCALL 0431            ; len[15:8] -> 0x000A
F88B: 12 04 31   LCALL 0431            ; len[7:0]  -> 0x000B
F89F: 90 14 80   MOV DPTR,#1480h
F8A2: E0         MOVX A,@DPTR
F8A3: 64 05      XRL A,#05h
F8A5: 60 03      JZ   F8AA            ; space byte (addr[23:16]) == 5 ?
F8A7: 02 F9 66   LJMP F966            ; generic path
F8AA..F8C3:     ; slot-start test: (addr[15:0] & 0x07FF) == 0
```

Before that, `F896..F89E` rejects any `addr[23:16] >= 0x0F` with status `0x0C`.
So the host's absolute address is a **24-bit (space, offset) pair**:

| host address | firmware view |
|---|---|
| `0x00050000`–`0x00054FFF` | space `0x05`, offset `0x0000`–`0x4FFF` |
| 10 slots × `0x800` | slot *k* at offset `k·0x800` |

### 4.2 Write, then verify

```
F9D3..F9E5: if (len32 == 0) return 0xFE
F9EA: R7 = next payload byte ; XRAM 0x36D1 = R7
F9F2: 0x40 = XRAM[0x1480]                  ; space
F9F8: 0x41:0x42 = XRAM[0x1481:0x1482]      ; offset
FA05: push (0,1) ; R3=1,R2=0x36,R1=0xD1
FA10: LCALL 045B                           ; write XRAM 0x36D1 -> space, offset
FA1B: R3=1,R2=0x36,R1=0xD3
FA25: LCALL 04A9                           ; read space, offset -> XRAM 0x36D3
FA28: XRL A,R7 ; JNZ -> R7=0x0C ; RET      ; compare, fail with 0x0C
FA37: 32-bit address at 0x147F..0x1482 += 1
FA56: 32-bit length at 0x0008..0x000B -= 1
FA79: loop to F9D3
```

One `0x7A` message therefore writes `len` bytes, each with an immediate
read-back verify. The host sends 0x100-byte chunks (`len = 0x0100`), so one
slot is 8 messages plus the commit.

### 4.3 Slot-start clone (`0xE6 -> 0xE5`)

When a chunk's address is slot-aligned (`offset & 0x7FF == 0`) the handler
first **clones the whole committed 20 KB image into the working image** (two
loops: `[0, offset)` at `0xF8E8`, then `[offset, 0x5000)` at `0xF927`), so that
slots the host skipped (all-`0xFF` chunks are not sent) survive:

```
F8E8: 0x40 = 0xE6 ; R4:R5 = 0x0020 ; R3=1 ; R1:R2 = 0x1F71 ; LCALL 04A9   ; 0xE6 -> XRAM
F8F8: 0x40 = 0xE5 ; push (0,0x20) ; R3=1 ; R1:R2 = 0x1F71 ; LCALL 045B  ; XRAM -> 0xE5
F911: 0x41:0x42 += 0x20 ; loop while < 0x5000
```

(`bank0 0xF025` shows the mirror-image role for metadata: it reads
`space 0xE5/0xE6, offset 0x07E7 + 8·slot` — the per-record name/flags byte.)

### 4.4 The services behind `0x045B` / `0x04A9` / `0x04C1`

```
bank3/bank10 0x045B: 90 D9 C2 02 03 99   -> bank15 0xD9C2   (write block)
bank3/bank10 0x04A9: 90 E6 F8 02 03 99   -> bank15 0xE6F8   (read block)
bank3/bank10 0x04C1: 90 D2 A7 02 03 99   -> bank15 0xD2A7   (refresh/commit page)
```

Each of them installs the type byte and jumps through a **runtime pointer**:

```
bank15 D9C2: 8Eh = (8Eh & 0xF8) | 2
             ...
             LCALL 1B7E( [0x3276:0x3277], ... )     ; 1B7E = CLR A ; JMP @A+DPTR
             ......
             ......
bank15 E6F8: 8Eh = (8Eh & 0xF8) | 2
             LCALL 1B7E( [0x3263:0x3264], ... )
             ......
bank15 D2A7: 8Eh = (8Eh & 0xF8) | 2
             LCALL 1B7E( [0x3265:0x3266], ... )
             ......
```

`bank15 0xDA61` installs them (Ghidra: `uEXTMEM3276 = 0xF0; uEXTMEM3277 = 0xB2`
etc.):

| cell | value | role |
|---|---|---|
| XRAM `0x3276/0x3277` | `0xF0B2` | write block/byte |
| XRAM `0x3263/0x3264` | `0xF12A` | read block |
| XRAM `0x3265/0x3266` | `0xF000` | refresh / page commit |

The three service stubs bracket the call with
`SFR 0x8E = (SFR 0x8E & 0xF8) | 2` / `SFR 0x8E &= 0xF8`. Reading SFR `0x8E`
bits 0-2 as the **code-bank latch for these pointers** is the only reading
that lands on executable code: the calling bank is 15 (erased `0xFF` at
`0xF0B2`), while **bank 2 `0xF0B2` is a coherent routine** and several other
banks carry variants of the same library. Under that reading the pointer
targets are `bank2 0xF0B2` (write), `bank2 0xF12A` (read) and `bank2 0xF000`
(refresh). *This bank-latch interpretation is inferred, not proven.*

`bank2 0xF0B2` (Ghidra, bank 2):

```c
void FUN_CODE_f0b2(undefined1 *p, undefined1 hi, undefined1 byte) {
  **(undefined1 **)(CONCAT11(hi,*p) + 4) = byte;   /* data register   */
  *(byte *)(CONCAT11(hi,*p) + 6) |= 1;             /* start/busy bit  */
}
```

i.e. the service takes an 8-byte **descriptor in code space** that names a
data register and a status/control register; the byte is written to the data
register and bit 0 of the control register is set. This is a **memory-mapped
controller interface** (the GSP1101 board carries an EPM3032A CPLD for the
address decode), not bit-banged SPI and not 8051 internal-flash IAP: there is
no IAP SFR sequence, no `AA 55` unlock write, and no bit-bang loop on this
path.

---

## 5. Where the record lives

Three cells of the message (space, offset, length) plus two spaces:

| | space | use |
|---|---|---|
| working image | `0xE5` = `0xE0|0x05` | written by every `0x7A` chunk, byte-by-byte with verify |
| committed image | `0xE6` | written only by the `0x73/0x30` commit (20 KB block copy) |

* 20 KB = 10 × 2 KB = exactly the host's `0x50000`–`0x54FFF` window.
* `flag == 0` copies nothing (temporary cabinet). Any non-zero flag copies
  `0xE5 -> 0xE6`; `flag == 1` additionally rebuilds the directory
  (`0xA0D0(1)`) and hard-resets (`0x20B0`). That is the firmware side of the
  host's *"Store cabinet to GSP1101, else it will be a temporary cabinet"*
  toggle.
* The reset, the `FLASH ERASE ERROR` / `FLASH WRITE ERROR` / `FLASH BUSY` /
  `INIT SECTOR ERROR` strings (bank 15 `0x345E`–`0x3503`), the `Addr %02x%04Xh`
  formatter (bank 10 `0x7749`) and the 16 Mbit "GSP1101 OS" flash in the parts
  list all point at the committed space being the **user-data flash**. The
  20 KB copy is why an interrupted store costs all user presets: it rewrites
  the shared user-data sectors.

**Proven:** the two spaces, their contents, the copy direction and the reset.
**Inferred:** that space `0xE6` is the external 16 Mbit flash and `0xE5` the
RAM shadow. **Not demonstrated:** the physical address of slot *k* inside the
flash, or which of the CPLD's chip selects is used.

---

## 6. Read-back when a user slot is selected

What exists:

* The read service is real and used: `0x04A9` (bank15 `0xE6F8` → pointer
  `0x3263`) reads a 16-bit-offset block of any space into XRAM. It is used
  (a) for the per-byte verify in `0x7A`, and (b) for the `0xE6 -> 0xE5` clone
  in §4.3. So *bytes can get out of the store into RAM*; that mechanism is
  proven.
* The metadata read-back is also real: `bank0 0xF025` reads the record byte at
  `space 0xE5/0xE6, offset 0x07E7 + 8·slot`, which is the name/flags cell of
  the 2 KB record.
* The block-pump/staging chain around `0x1483` is reached from
  `bank15 0xDBBE -> 0xD800 -> 0xD7D9`, `bank14 0xB590 -> 0xC9F9` and the
  `bank15 0xBC9B` consumer (caller `0xB550`) — i.e. from the preset/parameter
  code. Neither `0x7A` (`0xF859`) nor `0x73` (`0x9D8D`) calls any of them.

What does **not** exist in the C63 image:

* **No routine copies a stored cab into the DSP stream buffer `0x2603`.** The
  only three sites that build the destination `0x2603 + 3 + offset` literally
  are (`bank4 0xF666`, `bank14 0xDE60`, `bank15 0xD807`), and each is fed by
  its own ring/counter (`0x24xx` in bank 4, `0x1483` in banks 14/15).
* **No storage-service call site lies in a DSP-stream function.**
  `agent_gsp73_storage_sites.py` classifies all 82 `LCALL 0x045B/0x04A9/0x04C1/
  0x04A3` sites against the C63 inventory: **0** of them are in a function that
  also touches `0x2603`, `0x2704/0x2705`, `0x24FD`, `0x1483`, `0x14C3` or
  `0x14C5`.

So the *playback* read-back (slot → coefficients → DSP) is **not demonstrated**
in the 8051 image. The three remaining explanations, in order of likelihood:

1. The DSP/CPLD reads the committed user-data flash directly (the same flash
   that holds the OS image is on the DSP bus), so the 8051 only has to write
   it — which is exactly what `0x7A`/`0x73` do.
2. The coefficients are copied into the preset edit buffer by a path that uses
   the *preset* descriptor stream (0x2D/0x39), not the cab record.
3. The read-back lives in a bank that is not in the 1 MB image (unlikely — all
   16 code banks are present).

Explanation 3 is excluded by construction: the image is the complete 16-bank
code space, and the store services are all present in it.

---

## 7. What this changes elsewhere

* `05_evidence/2026-12-01_gsp_block_pump.md` and
  `06_deliverable/gsp1101_user_cab_path.md` describe the `0x1483 -> 0x2603`
  pump as the user-cab receive path. It is **not**: the C63 `0x7A` handler
  never touches `0x1483`, `0x14C3`, `0x14C5`, `0x2603`, `0x2704` or `0x2705`
  (checked byte-wise). The pump is the preset/parameter block pump.
* `gsp1101_to_rp500_feasibility.md` §11.7 ("no `0x7A`/`0x73` receiver") is
  superseded by §2–§4 above.
* The RP500 dispatch table address in `rp500_preset_dispatch.md` is `0x698D`,
  not `0x699E`, and the entry format is `<hi><lo><id>` (see §1).

---

## 8. Proven / inferred / not demonstrated

**Proven (byte-level, reproducible):**

1. `bank3 0xEC05` is the host message dispatch table; entry format
   `<handler_hi> <handler_lo> <case_value>`; 31 ids; default `0xED28`.
2. The far-call resolution (`0x027C+0x13k` → `MOV P1,#0xF0|k`) and its
   validation through id `0x39` MOVE_PRESET → `bank0 0xD870`.
3. `0x73` → thunk `bank3 0x07E5` → `bank0 0xDD2C`.
4. The sub-opcode chain at `0xDD2C` decodes to `02, 05, 10, 30, 01`;
   the `0x30` branch is `0xDE60`, new in C63 (absent in C48/v20/v11).
5. `0xDE60` consumes `01`, then `cabIdx` (→ R7), then `flag` (→ R5), and calls
   `bank10 0x9D8D`.
6. `bank10 0x9D8D` acknowledges with `0xFE` (→ `0x7E`); when `flag != 0` it
   refreshes space `0xE6` and copies `0x5000` bytes from space `0xE5` to space
   `0xE6` in `0x20`-byte blocks; when `flag == 1` it also rebuilds the record
   directory (`0xA0D0(1)`) and hard-resets
   (`0x20B0: CLR EA ; MOV P1,#FFh ; LJMP 0`).
7. `0x7A` → `bank3 0xF859`: 32-bit address → `0x147F..0x1482`, 16-bit length →
   `0x0008..0x000B`, reject space ≥ `0x0F`, write each payload byte to
   `space (0xE0|addr[1])` at `addr[3:2]`, read it back and compare, error `0x0C`
   on mismatch, advance address, decrement length.
8. A slot-aligned chunk clones the whole committed `0xE6` image into the
   working `0xE5` image first (`0xF8E8..0xF962`).
9. The storage services are runtime pointers in XRAM (`0x3276` write / `0x3263`
   read / `0x3265` refresh), installed by `bank15 0xDA61`, called under
   `SFR 0x8E |= 2`.
10. Success replies map `0xFE -> 0x7E` (`bank15 0xEBA7`).
11. No storage-service call site is in a DSP-stream function (0/82).

**Inferred:**

* Space `0xE6` is the user-data flash and `0xE5` a RAM shadow (evidence: 20 KB
  size, hard reset after the copy, FLASH strings, 16 Mbit flash part, the
  "interrupted store loses all presets" warning).
* `0xE6` is a *different* physical store from `0xE5`, not merely a different
  type code (evidence: the commit copies between them and resets only after
  the copy).
* `SFR 0x8E` bits 0-2 select the **code bank** for the service pointers, so
  `0xF0B2`/`0xF12A`/`0xF000` mean bank 2 (the only coherent target; bank 15's
  page is erased).
* `bank2 0xF0B2`'s descriptor pair (data register + control bit) is a
  CPLD-mediated flash/EEPROM controller port; the exact register addresses are
  not recovered.

**Not demonstrated:**

* The physical/linear address of user slot *k* in the flash, and the device.
* Which code (if any) copies a committed cab back out for playback, and how the
  DSP receives the coefficients. No store → `0x2603`/`0x1483` path exists.
* The meaning of `bank9 0x5CE5` / `0x6571` / `0x5CF2` and of `0x05C3`'s
  `cabIdx+0x1A` argument.
* `0x046D`'s descriptor values and the `0x1842` `F7 5A 98` / `E5` headers
  inside `0x9D8D` (partially decoded only).

---

## 9. Reproduce

```powershell
# 1. structural table hunt over every image
python 04_analysis_scripts\agent_gsp73_scan_tables.py

# 2. resolve every id through the banked thunks (writes 05_evidence/agent_gsp73_dispatch.tsv)
python 04_analysis_scripts\agent_gsp73_dispatch.py

# 3. walk the 0x73 / 0x7A path with annotated addresses
python 04_analysis_scripts\agent_gsp73_commit.py

# 4. classify all storage-service call sites (writes 05_evidence/agent_gsp73_storage_sites.tsv)
python 04_analysis_scripts\agent_gsp73_storage_sites.py
```

Ghidra (private project, never the shared ones):

```powershell
& "D:\Program Files\OpenCode\ghidra-12.2\ghidra_12.2_PUBLIC\support\analyzeHeadless.bat" `
  "$env:TEMP\opencode\agent_gsp73_proj" agent_gsp73 `
  -import "08_ghidra_banks\c63_flat_bank10.bin" -overwrite `
  -processor "8051:BE:16:default" `
  -scriptPath "04_analysis_scripts\ghidra_scripts" `
  -postScript agent_gsp73_DecAt.java 9D8D A0D0 BE01
```

`agent_gsp73_DecAt.java` disassembles and creates a function at each address if
the stock analyzer missed it, then decompiles. (Java requires the public class
name to equal the file name, hence the lowercase class.)

Artifacts added by this analysis (all new, no tracked file modified):

```
04_analysis_scripts/agent_gsp73_scan_tables.py
04_analysis_scripts/agent_gsp73_dispatch.py
04_analysis_scripts/agent_gsp73_commit.py
04_analysis_scripts/agent_gsp73_storage_sites.py
04_analysis_scripts/ghidra_scripts/agent_gsp73_DecAt.java
05_evidence/agent_gsp73_report.md
05_evidence/agent_gsp73_dispatch.tsv        (generated)
05_evidence/agent_gsp73_storage_sites.tsv   (generated)
```
