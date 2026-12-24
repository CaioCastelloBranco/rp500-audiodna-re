# GSP1101 block pump at XRAM `0x1483` — structure and address-space collision

**Date:** 2026-12-01. **Image:** GSP1101 C63, corrected flat extraction.
**Question:** how are `0x1483`/`0x14C3` filled (the `0x7A` receive path)?
**Answer so far:** they are a **generic 64-byte block pump** shared with the
preset/parameter path, not a user-cab-specific receive buffer. Two earlier
readings of the copy loop were wrong and are corrected here.

---

## 1. The drain loop is indexed (correction)

Bank 15 `0xD7D9` (also bank 14 `0xDE32`) drains the block:

```
D7D9: MOV DPTR,#14C3 ; MOVX A,@DPTR ; MOV R7,A     ; count
      JZ exit
D7E0: MOV DPTR,#2705 ; MOVX A       ; total
      DEC A                          ; length - 1
D7E6: MOV DPTR,#2704 ; MOVX A       ; current offset
      XRL A,R6 ; JZ exit
D7F0: MOV DPTR,#14C5 ; MOVX A ; MOV R7,A ; INC A ; MOVX @DPTR,A
D7F7: MOV A,#83h ; ADD A,R7 ; MOV DPL,A
      CLR A ; ADDC A,#14h ; MOV DPH,A       ; source = 0x1483 + R7
      MOVX A,@DPTR
D803: MOV DPTR,#2704 ; MOVX A ; ADD A,#03h
      MOV DPL,A ; CLR A ; ADDC A,#26h ; MOV DPH,A
      MOVX @DPTR,A                          ; dest = 0x2603 + 3 + offset
D818: index = 0x14C5 & 0x3F                 ; 64-byte ring
D824: count--  (0x14C3)
```

So the earlier statement that the copy "builds `DPTR = 0x1483` with no scaling"
is **wrong**: it adds `R7`, the post-incremented ring index `0x14C5`, masked to
`0x3F`. The index does advance; it is a byte ring, not a scaled record index.

## 2. The 5-byte table is a different address space (correction)

Banks 14/15 also reference `0x1480`, `0x1482`, `0x1484` with a **5-byte stride**:

```
bank 15 0x425F: MOV A,R3 ; MOV B,#5 ; MUL AB
                ADD A,#80h ; MOV DPL,A
                CLR A ; ADDC A,#14h ; MOV DPH,A
                CLR A ; MOVC A,@A+DPTR      ; code space 0x1480 + 5*R3
```

The access is **`MOVC`** (code space), and the same code appears in bank 14
(`0x3DE7`, `0x3E03`, `0x3F82`). It is a 5-byte-record table at bank-relative
`0x1480/0x1482/0x1484`, unrelated to XRAM `0x1483` despite the identical number.
The earlier note conflated the two because both show `0x1483`.

## 3. The `0x1483` record layout (base-parameterised)

Several routines take the record base from IRAM `0x45/0x46`. When that base is
`0x1483`, the accesses resolve to:

| Offset | Address | Seen at | Role (conservative) |
|---:|---:|---|---|
| `+0x40` | `0x14C3` | bank 3 `E9EC`; bank 15 `D824` | byte count, decremented |
| `+0x42` | `0x14C5` | bank 15 `D7F0`, `D818` | ring index, post-incremented, `& 0x3F` |
| `+0x43` | `0x14C6` | bank 0 `E55A`, `E593` | status flags (`ORL #2`, `ANL #FD`) |
| `+0x45` | `0x14C8` | bank 15 `D82C` | completion flag (set to 1 when count = 0) |
| `+0x4B` | `0x14CE` | bank 3 `EA74` | validator output |
| `+0x52` | `0x14D5` | bank 3 `EA66` | validator output |
| `+0xDC` | `0x155F` | bank 3 `EA25` | pair, compared |
| `+0xDD` | `0x1560` | bank 3 `EA18` | pair, compared |
| `+0xE8` | `0x156B` | bank 3 `EA4D` | pair, mirrored to `0x36CD` |
| `+0xEA` | `0x156D` | bank 3 `EA3D` | pair, mirrored to `0x36CC` |
| `+0x103` | `0x1586` | bank 3 `EA08` | pair, compared with `CJNE` |
| `+0x104` | `0x1587` | bank 3 `E9FA` | pair, compared with `CJNE` |

Payload bytes live at `base+0x00..0x3F` (the 64-byte ring). The fields from
`+0x40` onward are transfer state. Bank 3 `0xE960` is the validator: it first
compares the base (`0x45/0x46`) against `0x1483`, and on a mismatch or a failed
state check sets the error bit `DBh`.

Sites that load `(0x45,0x46) = (0x14,0x83)` before calling shared routines:
bank 0 `E554`/`ED28`, bank 4 `CC11`/`CC7C`/`F5DD`, bank 6 `F378`, bank 9
`9AF4`/`9C10`/`9CAC`/`9E5A`/`B654`, bank 10 `F0BA`, bank 11 `F8B3`, bank 13
`F6E8`, bank 14 `B36A`, bank 15 `B60F`/`B667`/`E495`/`E4C7`/`E4D0`.

## 4. What this means for the `0x7A` question

- The block is **generic preset/parameter plumbing**. The existing C48-vs-C63
  comparison already shows C48 (which has no user cabs) carries the same loader
  and the same source-side cells (`0x1483`, `0x14C5`, `0x14C3`); only the
  destination stream moved (`0x2445`/`0x2546` → `0x2603`/`0x2704`).
- A dedicated `0x7A`/`0x73` receiver is still **not located** in either 8051
  image (consistent with `gsp1101_to_rp500_feasibility.md` §11.7). The
  instruction-level producer of `0x1483+0x00..0x3F` is therefore **not proven**;
  what is proven is that the consumer is base-parameterised and shared.
- This slightly reframes the port: the RP500 does not need a new `0x7A` parser
  for playback if a record can be placed in the block. What it lacks is the
  second DSP stream itself (`0x2603` → `0xD070` with length and `0xF5`), which
  is already the subject of `rp500_port_hooks.md`.

## 5. Reproduce

```powershell
python 04_analysis_scripts\gsp_block_pump.py
```

It prints the drain loop, resolves every `base+imm` field against `0x1483`, and
shows that the five-byte table is `MOVC` code space.
