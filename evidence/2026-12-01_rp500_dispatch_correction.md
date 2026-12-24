# RP500 MIDI dispatch — corrected table (31 cases, `0x698D`)

**Date:** 2026-12-01. **Image:** `rp500_v20.bin`.
**Trigger:** the `0x7A`/`0x73` receiver inquiry. The earlier table was parsed at
`0x699E` with `<case, hi, lo>` field order; the real table is at `0x698D` with
`<hi, lo, case>`. Every handler after the first few was therefore paired with
the wrong message id.

---

## 1. The dispatcher, proved

Bank 7 `0x697A` reads the message byte and calls the C51 switch helper:

```
697A: MOV R0,38h
697C: MOV @R0,#FEh
697E: MOV A,32h
6980: ADD A,#2Eh
...
6989: MOVX A,@DPTR          ; A = message id
698A: LCALL 17F9            ; ?C?CCASE
698D: <table>               ; table starts at the return address
```

`?C?CCASE` at `0x17F9`:

```
17F9: POP DPH ; POP DPL      ; DPTR = 0x698D
17FD: MOV R0,A
17FE: CLR A ; MOVC A,@A+DPTR
1800: JNZ 1814               ; entry[0] != 0 -> compare entry[2] with the id
1802: MOV A,#1 ; MOVC A,@A+DPTR
1805: JNZ 1814
1807: INC DPTR ; INC DPTR     ; entry[0]=entry[1]=0 -> default
1809: MOVC A,@A+DPTR         ; entry[2]
180A: MOV R0,A
180B: MOV A,#1 ; MOVC A,@A+DPTR
180E: MOV DPL,A ; MOV DPH,R0 ; jump to the 16-bit handler
1814: MOV A,#2 ; MOVC A,@A+DPTR
1817: XRL A,R0 ; JZ 1809      ; entry[2] == id -> handler = entry[0:1]
181A: INC DPTR ; INC DPTR ; INC DPTR
181D: SJMP 17FE
```

So each entry is **`<handler_hi, handler_lo, case>`**. A `00 00` marker means
"default"; the next two bytes are the default handler. The RP500 table:

- `0x698D`: first entry, `69 EE 01` → handler `0x69EE`, case `0x01`.
- 31 entries, ending at `0x69E7` (`6A 93 7F`).
- `0x69EA`: `00 00 6A 99` → default handler `0x6A99`.
- `0x69EE` is the first handler body *after* the table — not a table address
  (the earlier "handler 0x69EE is inside the table" objection is wrong: the
  table ends at `0x69E9`).

## 2. The 31 cases

| ID | Handler | First action | ID | Handler | First action |
|---:|---|---|---:|---|---|
| `01` | `69EE` | inline (identity/handshake) | `2B` | `6A53` | `LCALL C9FF` |
| `02` | `6A93` | unsupported (`@R0 = FF`) | `2C` | `6A58` | `LCALL BCA7` |
| `08` | `6A25` | `LCALL AF24` | **`2D`** | **`6A5D`** | **`LCALL B80C`** |
| `09` | `6A93` | unsupported | **`39`** | **`6A62`** | **`LCALL 8BCD`** |
| `10` | `6A6C` | `LCALL B9A3` | **`3A`** | **`6A67`** | **`LCALL ABD2`** |
| `11` | `6A71` | `LCALL BEC0` | `40` | `6A0C` | `LCALL DDAD` |
| `18` | `6A7B` | `LCALL E284` | `41` | `6A11` | `LCALL 0D79` |
| `19` | `6A80` | `LCALL B4BB` | `51` | `6A93` | unsupported |
| `1B` | `6A85` | `LCALL E243` | `55` | `6A8A` | `LCALL EBB8` |
| `20` | `6A76` | `LCALL ACF9` | `71` | `6A2A` | inline |
| `21` | `6A16` | `LCALL CA93` | `72` | `6A49` | `LCALL E69E` |
| `22` | `6A93` | unsupported | **`73`** | **`6A3A`** | **`LCALL A328`** |
| `28` | `6A1B` | `LCALL C2BB` | **`74`** | **`6A3F`** | **`LCALL EA25`** |
| `29` | `6A20` | `LCALL 9F00` | **`7A`** | **`6A44`** | **`LCALL 9192`** |
| `2A` | `6A4E` | `LCALL E3BA` | `7E`/`7F` | `6A93` | unsupported |

Default: `0x6A99` (`MOV R0,38h ; CLR A ; MOV @R0,A`).

## 3. What the old table got wrong

The old parse started at `0x699E` and read `<case, hi, lo>`. `0x699E` is a real
entry (`11 6A 7B`, case `0x11`, handler `0x6A7B`), so the result looked
plausible, but it **paired each handler with the previous entry's case**. The
material swaps:

| Message | Old (wrong) | Correct |
|---|---|---|
| `0x2D` RECEIVE_PRESET_PARAMETERS | `0x6A62` → `8BCD` | `0x6A5D` → **`B80C`** |
| `0x39` MOVE_PRESET | `0x6A67` → `ABD2` | `0x6A62` → **`8BCD`** |
| `0x3A` | `0x6A0C` → `DDAD` | `0x6A67` → **`ABD2`** |
| `0x73` | `0x6A3F` → `EA25` | `0x6A3A` → **`A328`** |
| `0x74` | `0x6A44` → `9192` | `0x6A3F` → **`EA25`** |
| `0x7A` | `0x6A93` unsupported | `0x6A44` → **`9192`** |
| `0x51` | `0x6A8A` → `EBB8` | `0x6A93` unsupported |
| `0x55` | `0x6A2A` inline | `0x6A8A` → `EBB8` |

## 4. The `0x7A` entry is real

`0x9192` reads six payload bytes, stores four to XRAM `0xF4A5..0xF4A8` (a
32-bit value) and two more to `0xF1A8/F1A9`, then compares the 32-bit value
against `0x00000E00` and `0x00000F00` through `0x16A7` (`MOV R0..R3`, `CLR C`).
That is an **address-range check for a block write** — exactly the RP500
updater's `0x7A` block handler described in
`05_evidence/2026-11-11_software_audit.md`. It is not an "unsupported" stub.

`0x73 → A328` likewise branches on payload values `2/3/5/0x0F` and emits a
`0x74` command; this is the updater's control/commit path. `0x74 → EA25` is the
mode selector (values 4/12) the old page attributed to `0x73`.

## 5. Consequences

- **MOVE_PRESET is `0x39 → 8BCD`, not `0xABD2`.** The `0xABD2` handler is
  message `0x3A`. The storage trail that followed `0xABD2 → 0x0B4B → 0xD8AD`
  was therefore chasing message `0x3A`, not MOVE_PRESET — another reason the
  "`0xD8AD` is the preset store" premise was wrong.
- **RECEIVE_PRESET_PARAMETERS is `0x2D → B80C`.**
- The RP500 does implement `0x7A` (updater block write), so "no `0x7A` handler
  in the RP500" is false. What it does **not** implement is the GSP's
  user-cab-specific *use* of `0x7A`.
- The gdigi id list in `rp500_preset_protocol.md` is still the right id list
  (0x2D = receive, 0x39 = move); only the firmware handler addresses attached
  to those ids in the older notes were shifted.

## 6. Reproduce

```python
d = open("01_source_firmware/rp500_v20.bin", "rb").read()
b7 = d[7*0x10000:8*0x10000]
p, rows = 0x698D, []
while True:
    hi, lo, case = b7[p], b7[p+1], b7[p+2]
    if hi == 0 and lo == 0:
        default = (b7[p+2] << 8) | b7[p+3]
        break
    rows.append((case, (hi << 8) | lo)); p += 3
assert len(rows) == 31 and default == 0x6A99
assert dict(rows)[0x7A] == 0x6A44 and dict(rows)[0x39] == 0x6A62
assert dict(rows)[0x2D] == 0x6A5D and dict(rows)[0x73] == 0x6A3A
```
