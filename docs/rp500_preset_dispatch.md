# RP500 preset / MIDI message dispatch

**Status:** Phase 2 subsystem page, corrected 2026-12-01. Static analysis;
nothing flashed.
**Image:** `rp500_v20.bin`, bank 7. **Tools:** `d51` (byte-level; no Ghidra).
**Evidence:** `05_evidence/2026-12-01_rp500_dispatch_correction.md`.
**Behavioural detail:** `rp500_preset_protocol.md` (gdigi cross-check, payloads).

---

## 1. The dispatch table

Bank 7 `0x697A` reads the message byte and calls the C51 `?C?CCASE` helper at
`0x17F9`; the table follows the `LCALL` at **`0x698D`**. Entries are
**`<handler_hi, handler_lo, case>`**; `00 00` marks the default, whose 16-bit
handler follows.

```
0x698D: 69 EE 01   -> handler 0x69EE, case 0x01
...
0x69E7: 6A 93 7F   -> handler 0x6A93, case 0x7F
0x69EA: 00 00 6A 99 -> default handler 0x6A99
```

There are **31 cases** (`0x01`–`0x7F`, sparse). An earlier version of this page
parsed from `0x699E` with `<case, hi, lo>` order; that paired handlers with the
previous entry's id (see the correction note). The table below is the
`?C?CCASE`-confirmed mapping.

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

## 2. `MOVE_PRESET` (`0x39`)

```
0x6A62: 12 8B CD   LCALL 0x8BCD
0x6A65: 80 26      SJMP 0x6A8D
```

`0x8BCD` reads the record fields through `0x0ABB`, requires the mode byte to be
`1` or `4` (error `0x06` otherwise), and calls `0xB8DA` with buffer base
`0xFB7A`. The payload layout is in `rp500_preset_protocol.md`.

The map is:

```
MIDI frame -> dispatch 0x698D -> 0x39 -> 0x6A62 -> LCALL 0x8BCD (MOVE_PRESET)
```

**Correction:** `0xABD2` is message **`0x3A`**, not `0x39`. The earlier page
followed `0xABD2 → 0x0B4B → 0xD8AD` as the "MOVE_PRESET storage trail"; that
was the `0x3A` path (which emits a DSP-mailbox command). `0xD8AD` is a DSP
emitter, not storage — see `rp500_storage.md`.

## 3. `RECEIVE_PRESET_PARAMETERS` (`0x2D`)

```
0x6A5D: 12 B8 0C   LCALL 0xB80C
```

`0xB80C` reads the parameter payload through `0x0ABB`, requires the first
payload byte to be `1`, sets `0xFBFA = 1` and `SETB 0Ah`, and reports error
`0x0C` otherwise. The payload format is in `rp500_preset_protocol.md`.

## 4. Cross-product warning: the `0x7A`/`0x73` collision

The GSP user-cab upload uses opcodes `0x7A` (data) and `0x73` (commit). The
RP500 also implements both opcodes, but as **firmware-updater** handlers:

| ID | RP500 handler | Behaviour |
|---:|---|---|
| `0x7A` | `0x9192` | reads a 32-bit address + length and validates it against `0x0E00`/`0x0F00` ranges — block write |
| `0x73` | `0xA328` | branches on payload `2/3/5/0x0F` and emits a `0x74` command — updater control/commit |
| `0x74` | `0xEA25` | mode selector (payload `4`/`12`) |

So the RP500 **does** have a `0x7A` handler, but it is not the GSP's user-cab
write. The opcode numbers collide; the handlers and address spaces do not. A
user-cab receiver cannot reuse the RP500's `0x7A` path as-is.

The earlier statement "`0x7A` is mapped to the unsupported stub" was an artefact
of the shifted table; `0x7E`/`0x7F` are the unsupported entries.

## 5. What this settles

- The RP500's MIDI dispatch is a **31-entry** table at `0x698D`, walked by
  `?C?CCASE`; every handler is directly callable.
- The gdigi ids used by the protocol analysis are all present (`0x22`, `0x29`,
  `0x2B`, `0x2C`, `0x2D`, `0x39`, …), now with the correct handler pairing.
- `MOVE_PRESET` is `0x39 → 0x8BCD`; `RECEIVE_PRESET_PARAMETERS` is
  `0x2D → 0xB80C`; `0x3A → 0xABD2`.
- Saving is a preset move, not a separate message.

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
print(len(rows), hex(default), hex(dict(rows)[0x39]), hex(dict(rows)[0x7A]))
# 31 0x6a99 0x6a62 0x6a44
```
