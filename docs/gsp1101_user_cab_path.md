# GSP1101 user-cab path (C63) — the feature being ported

**Status:** Phase 5 input. Static analysis; nothing flashed.
**Image:** GSP1101 C63, corrected flat extraction (bodies at `k·0x10008`).
**Coordinates:** all addresses here are corrected; the earlier handoff's GSP
instruction addresses are 8 lower.

---

## 1. The two halves

```
user cab bytes  ->  XRAM 0x1483 (staged, count 0x14C3)
                ->  XRAM 0x2603 (stream buffer, length cell 0x2704)
                ->  0xD070 byte stream, terminated by 0xF5
```

### 1.0 Two streams, not one

The GSP carries **both** the RP500-style descriptor stream and the user-cab
stream, and they sit next to each other in XRAM:

| | Descriptor stream | User-cab stream |
|---|---|---|
| handler | bank 15 `0xD53C` (and its peers) | bank 0 `0x2F1A` (every bank) |
| source | code `MOVC 0x3666 + counter` | XRAM `0x2603 + 3 + index` |
| counter/index | 16-bit `0x2601/0x2602` | 8-bit `0x24FD` |
| length | none | `0x2704` |
| terminator | none | `0xF5` |
| trigger | polls `0xD06E`, stall abort `0x7FF8` | interrupt, flag IRAM `0x19` |

The `0x2601/0x2602` counter sits **immediately before** the `0x2603` user-cab
buffer, which is why the earlier handoff's figures (`0x2603`, `0x24FD`,
`0x2704`) looked like one mechanism. They are two.

This is the important part for the port: the RP500 already has an equivalent of
the **descriptor** stream (base `0x2E3B`, counter `0xFF24/0xFF25`). What the
RP500 lacks — and what C54/C63 added — is the **second**, XRAM-sourced stream
with a length and a terminator.

### 1.1 Staging copy — bank 15 `0xD7F7` (also bank 14 `0xDE50`)

```
D7F7: 74 83      MOV A,#83h
D7F9: F5 82      MOV DPL,A
D7FB: E4         CLR A
D7FC: 34 14      ADDC A,#14h          ; DPTR = 0x1483 + index
D7FE: F5 83      MOV DPH,A
D800: E0         MOVX A,@DPTR         ; read staged byte
D801: FF         MOV R7,A
D802: 90 27 04   MOV DPTR,#2704h
D805: E0         MOVX A,@DPTR         ; length/offset cell
D806: 24 03      ADD A,#03h
D808: F5 82      MOV DPL,A
D80A: E4         CLR A
D80B: 34 26      ADDC A,#26h          ; DPTR = 0x2603 + (cell + 3)
D80D: F5 83      MOV DPH,A
D80F: EF         MOV A,R7
D810: F0         MOVX @DPTR,A         ; store into the stream buffer
```

So the record is copied from the staging area (`0x1483`) into the stream buffer
(`0x2603`), with an offset held in `0x2704`. The `+3` is structural: the first
three bytes of the stream buffer are not payload (see §2).

The copy is **indexed**: `R7` is `XRAM 0x14C5`, post-incremented and masked with
`0x3F`, so `0x1483` is a **64-byte ring**. `0x14C3` is the byte count
(decremented at `0xD824`) and `0x14C8` is the completion flag. The 5-byte-stride
table at `0x1480+5·R3` in banks 14/15 is a different address space (`MOVC`, code
space) and is not this buffer — see
`05_evidence/2026-12-01_gsp_block_pump.md`.

### 1.2 Stream handler — bank 0 `0x2F1A` (same offset in every bank)

This is an **interrupt routine** (saves ACC/DPTR/B/PSW/R6/R7, clears the global
enable bit `AAh` while it works, restores on exit).

```
2F32: E5 19      MOV A,19h            ; stream-active flag
2F34: 60 55      JZ 2F8B              ; not active -> exit
2F36: 90 27 04   MOV DPTR,#2704h
2F39: E0         MOVX A,@DPTR
2F3A: FF         MOV R7,A              ; R7 = length
2F3B: 90 24 FD   MOV DPTR,#24FDh
2F3E: E0         MOVX A,@DPTR
2F3F: 6F         XRL A,R7
2F40: 60 17      JZ 2F59              ; index == length -> send terminator
2F42: E0         MOVX A,@DPTR
2F43: FE         MOV R6,A
2F44: 04         INC A
2F45: F0         MOVX @DPTR,A          ; index++
2F46: 74 03      MOV A,#03h
2F48: 2E         ADD A,R6
2F49: F5 82      MOV DPL,A
2F4B: E4         CLR A
2F4C: 34 26      ADDC A,#26h          ; DPTR = 0x2603 + 3 + index
2F4E: F5 83      MOV DPH,A
2F50: E0         MOVX A,@DPTR          ; next byte
2F51: 90 D0 70   MOV DPTR,#D070h
2F54: F0         MOVX @DPTR,A          ; send to DSP
2F55: D2 17      SETB 17h
2F57: 80 1D      SJMP 2F76
2F59: 90 D0 70   MOV DPTR,#D070h
2F5C: 74 F5      MOV A,#F5h
2F5E: F0         MOVX @DPTR,A          ; terminator
```

## 2. State cells

| Cell | Role |
|---|---|
| IRAM `0x19` | stream active flag |
| XRAM `0x24FD` | stream index (byte) |
| XRAM `0x2704` | current offset (byte); destination is `0x2603 + 3 + offset` |
| XRAM `0x2705` | total length; compared as `length − 1` |
| XRAM `0x14C3` | staged byte count (decrements) |
| XRAM `0x14C5` | 64-byte ring index (`& 0x3F`) |
| XRAM `0x14C6` | status flags |
| XRAM `0x14C8` | completion flag |
| XRAM `0x1483` | 64-byte ring (payload `+0x00..0x3F`) |
| XRAM `0x155F`/`0x1560` | validator pair (compared) |
| XRAM `0x156B`/`0x156D` | validator pair (mirrored to `0x36CC`/`0x36CD`) |
| XRAM `0x1586`/`0x1587` | validator pair (compared) |
| XRAM `0x2603` | stream buffer (3-byte header + payload) |

## 3. Why this matters for the RP500 port

The RP500 stream is a **polling loop** over a **code-space** source with **no
length and no terminator**, while the GSP stream is an **interrupt routine**
over an **XRAM** source with an explicit **length** and an **`0xF5` terminator**:

| | RP500 (`0xBDE7`/`0xBE97`) | GSP descriptor (`0xD53C`) | GSP user cab (`0x2F1A`/`0xD7F7`) |
|---|---|---|---|
| source | code `MOVC 0x2E3B + index` | code `MOVC 0x3666 + counter` | XRAM `0x2603 + 3 + index` |
| index | 16-bit `0xFF24/0xFF25` | 16-bit `0x2601/0x2602` | 8-bit `0x24FD` |
| length | none | none | `0x2704` |
| terminator | none | none | `0xF5` |
| trigger | polling on `0xD06E` bits | polling on `0xD06E` bits | interrupt, flag `0x19` |
| staging | none | none | `0x1483` → `0x2603`, count `0x14C3` |

So "port the cab feature" is four concrete additions to the RP500, not one:
1. an XRAM staging path and a source buffer,
2. an index/length pair,
3. a terminator write,
4. either an interrupt or a polling equivalent that consumes the length.

The descriptor path needs no change: it already exists on both sides and the
GSP's version is the same shape.

## 4. Open

- ~~The staging byte is a fixed address, not an index.~~ **Corrected:** the copy
  at `0xD7F7` is `0x1483 + R7`, where `R7` is `0x14C5` post-incremented and
  masked to `0x3F`. The `0x1480/0x1482/0x1484 + 5·R3` accesses in banks 14/15
  are `MOVC` **code-space** reads of an unrelated 5-byte table, not this buffer.
- **The producer is the enqueue primitive, not the CAB_TYPE write.** Bank 15
  `0xC435` / bank 14 `0xCE62` checks `base == 0x1483` and increments `0x14C3`,
  `0x14C4`, `0x14C7`; its callers are the DSP packet builder and the DSP setup
  block, not the parameter writer. `IRAM 0x19 = 1` is written only at
  `0xD542`/`0xDAB7`, and the stream arm `0xD51B` is called only from
  `b15:CF6D` (DSP boot).
- **Setting CAB_TYPE does not start the stream.** CAB_TYPE is index 22 of the
  value array at XRAM `0x2D7E` (cell `0x2D94`); the setter is bank 9 `0xDFE5`
  (`0x1667 − 0x1651`, reject `≥ 0xB0`, store at `0x2D7E+index`). No
  `index == 22` special case exists in code.
- The `cab < 25` test at bank 0 `0xCF6D` indicates CAB_TYPE stores the **0..27
  name index**, not the `570..626` DSP id (an inference, but a strong one).
- The block is a **generic 64-byte pump** shared with the preset/parameter path
  (C48, which has no user cabs, carries the same source-side cells). A
  dedicated `0x7A`/`0x73` receiver is still not located in the GSP 8051 image;
  see `05_evidence/2026-12-01_gsp_cab_trigger.md`.
- Whether the GSP's `0xD070` writes also honour the `0xD06E`/`0xD070` handshake
  bits in this interrupt routine (the excerpt writes without a visible wait; the
  DSP may latch from the ISR and the wait happens elsewhere).

## 5. Reproduce

```python
d = open("c63_flat.bin", "rb").read()          # corrected extraction
b0 = d[0x00000:0x10000]
b15 = d[0xF0000:0x100000]
# 0x2F1A  stream handler   (index 0x24FD, length 0x2704, source 0x2603)
# 0xD7F7  staging copy     (0x1483 -> 0x2603)
```
