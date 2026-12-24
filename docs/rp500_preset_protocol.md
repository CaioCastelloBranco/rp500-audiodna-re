# The RP500's preset protocol (roadmap S2b) — recovered from gdigi

**Result: the RP500 speaks the gdigi/HMG preset protocol, and "save preset" is
a single message whose framing is now known exactly.**

This closes S2b (the transport a user IR would use). It also **corrects** part
of S2's conclusion — see the last section.

---

## 1. The protocol match is exact, not circumstantial

gdigi (archived in `07_open_source_tools/gdigi/`, a third-party host tool for
DigiTech pedals) uses these message IDs:

| ID | gdigi name |
|---|---|
| `0x18` | `REQUEST_BULK_DUMP` |
| `0x19` | `RECEIVE_BULK_DUMP_START` |
| `0x1B` | `RECEIVE_BULK_DUMP_END` |
| `0x21` | `REQUEST_PRESET_NAMES` |
| `0x22` | `RECEIVE_PRESET_NAMES` |
| `0x28` | `REQUEST_PRESET_NAME` |
| `0x29` | `RECEIVE_PRESET_NAME` |
| `0x2A` | `REQUEST_PRESET` |
| `0x2B` | `RECEIVE_PRESET_START` |
| `0x2C` | `RECEIVE_PRESET_END` |
| `0x2D` | `RECEIVE_PRESET_PARAMETERS` |
| `0x39` | `MOVE_PRESET` |

The RP500 firmware has a **message dispatch table at bank 7 `0x698D`** walked by
the C51 `?C?CCASE` helper (`0x17F9`): entries are
`<handler_hi> <handler_lo> <id>`, 31 cases, with a `00 00` default marker whose
handler is `0x6A99`. All twelve gdigi IDs are present:

```
bank 7 0x698D (gdigi ids):
  18 -> 6A7B   19 -> 6A80   1B -> 6A85   21 -> 6A16   22 -> 6A93
  28 -> 6A1B   29 -> 6A20   2A -> 6A4E   2B -> 6A53   2C -> 6A58
  2D -> 6A5D   39 -> 6A62
```

**12 of 12.** The full 31-case table and the `?C?CCASE` proof are in
`05_evidence/2026-12-01_rp500_dispatch_correction.md`. `0x22` maps to the inline
`0xFF` stub (`0x6A93`); that is what the table says and it is flagged as
unresolved rather than assumed meaningful.

### 1.1 Built-in preset records

The firmware carries **40 records of 987 (`0x3DB`) bytes** at bank 0 `0x2CE7`
(v12/v14 `0x2B67`): `name[10]`, `00 00`, a `u16` tag, 147 ×
`{u8 type, u8 id, u32 BE value}` stream records, and a 91-byte fast-table block.
The names run from `RECTO` to `JUMP PNL`. Full layout and evidence:
`05_evidence/2026-12-01_rp500_presets.md`.

## 2. How gdigi saves a preset

`gdigi.c:1045` — *store_preset_name*:

```c
void store_preset_name(int x, const gchar *name)
{
    GString *msg = g_string_sized_new(6);
    g_string_append_printf(msg, "%c%c%c%c%s%c%c",
                           PRESETS_EDIT_BUFFER, 0, /* source */
                           PRESETS_USER, x,        /* destination */
                           name, 0,                /* name */
                           1);                     /* load */
    send_message(MOVE_PRESET, msg->str, msg->len);
}
```

⇒ **`MOVE_PRESET` (0x39) payload:**

| offset | size | field |
|---|---|---|
| 0 | 1 | source bank (`4` = edit buffer) |
| 1 | 1 | source index |
| 2 | 1 | destination bank (`1` = user) |
| 3 | 1 | destination index |
| 4 | n+1 | preset name, NUL-terminated |
| … | 1 | flags (`1` = load) |

`gdigi.c:1027` — *switch_preset* is the same message with the banks swapped
(source = the slot, destination = the edit buffer).

The parameters themselves are pushed separately with **`RECEIVE_PRESET_PARAMETERS`
(0x2D)**: a count (BE16) followed by `<paramId:BE16> <position> <value>` per
parameter (`gdigi.c:994`). The device answers a save with the notification
`NOTIFY_PRESET_STORED` (1) or `NOTIFY_PRESET_MOVED` (3).

The device can also **dump everything**: `REQUEST_BULK_DUMP` (0x18) →
`RECEIVE_BULK_DUMP_START` (0x19) → messages → `RECEIVE_BULK_DUMP_END` (0x1B);
gdigi writes that straight to a backup file (`create_backup_file`).

## 3. gdigi's bank list — the platform has several preset back-ends

| gdigi | value | meaning |
|---|---|---|
| `PRESETS_SYSTEM` | 0 | factory/system |
| `PRESETS_USER` | 1 | the user's own slots |
| `PRESETS_ARTIST` | 2 | artist presets |
| `PRESETS_MEDIA_CARD` | 3 | **on a card** |
| `PRESETS_EDIT_BUFFER` | 4 | the RAM copy being edited |
| `PRESETS_FACTORY2` | 5 | a second factory set |
| `PRESETS_EXTERNAL` | 6 | **external** storage |

The firmware reads the **4-byte header** in the `MOVE_PRESET` handler
(bank 7 `0x8BCD`, reached from `0x39 -> 0x6A62`): it requires the bank byte to
be `1` or `4` (`XRL A,#1` at `0x8BFA`) and then calls `0xB8DA` with the buffer
at `0xFB7A` to perform the move.

The `0xABD2` handler with the `R7 = 0x3B -> 0x0B4B -> 0xD8AD` branch is
message **`0x3A`**, not `0x39`; it is a different operation, and `0xD8AD` is a
DSP-mailbox emitter, not the store (see `rp500_storage.md`). For completeness,
that branch is:

```
AC03  MOV  A,@R1
AC04  XRL  A,#01h
AC06  DEC  R1
AC07  ORL  A,@R1
AC08  JZ   AC0F          ; bank == 1 (USER) ?
AC0A  MOV  R7,#03h       ; no  -> media card
AC0C  LJMP ACF2
AC0F  MOV  R7,#3Bh       ; yes -> USER
AC11  LCALL 0B4B         ; -> target 0xD8AD
```

The **preset descriptor index** is a table in **XRAM at `0xF912`**
(0x2D = 45 entries × 2 bytes), walked by the routine at bank 7 `0xD8B9`;
each non-empty entry points at a descriptor that is read with `MOVC` from
**code space**. So the volatile layer is: XRAM index → code-space descriptor.

> **Correction 2026-11-11.** This was previously written as `0xF9F2`. The
> walker at `0xD8C8` doubles the index with `ADD A,ACC` (`25 e0`), adds
> `#0x12`, then `ADDC #0xF9`, so the address is **`0xF912 + 2*i`**. The old
> audit check guarded this with `...count(...) >= 0`, which is always true;
> it now checks the actual arithmetic.

## 4. What this means for the port

| | Before | After |
|---|---|---|
| Transport for a user IR | "the GSP's Jcabinet protocol (`0x7A`/`0x73`, Super7, checksum)" | **the RP500's own preset protocol**: `RECEIVE_PRESET_PARAMETERS` (0x2D) to fill the edit buffer, then `MOVE_PRESET` (0x39) to commit it to a slot — framing now known exactly, and **no Super7, no checksum, no new protocol class** |
| Who else can talk to it | — | **gdigi already can** — a working, shipping client for the same service |
| Where the slots live | "a flash slot beside the presets" | still open. The earlier trail `0xABD2 → 0x0B4B → 0xD8AD` is the **`0x3A`** handler, and `0xD8AD` is a DSP emitter. The true MOVE path is `0x39 → 0x8BCD → 0xB8DA`; the physical store is still unidentified (`ERASE `/`FLERR `/`BUSY ` remain the leads). |

## 5. A correction to S2

S2 concluded "no external data device is driven" from the XDATA memory map.
That is **too strong**: the memory map only proves there is no **MOVX-visible**
device. A **bit-banged serial device (SPI/I²C) is invisible to it** — and the
firmware's own strings `ERASE ` (bank 7 `0x3FBD`), `FLERR ` (bank 15 `0x524C`),
`BUSY ` and `FACT RST  ` are exactly what such a driver emits.

Combined with gdigi's `PRESETS_MEDIA_CARD` (3) and `PRESETS_EXTERNAL` (6)
banks, the platform clearly has **more than one persistent back-end**, and the
RP500's user bank is one of them. The honest statement is therefore:

> The RP500's store is **U26, a 2 MB SST29AL016**; the 1 MB update map leaves
> 1 MB spare, and the application carries a full SST driver
> (`2026-12-01_rp500_flash.md`). The serial-EEPROM hypothesis is withdrawn.

The `ERASE `/`FLERR `/`BUSY ` strings belong to the SST driver, not to a
bit-banged bus. What remains open is the exact preset range/record size and the
indirect call edge from `0xB8DA` to the SST driver.

## 6. Next step

Locate the serial driver in bank 7 — the routine behind `ERASE ` / `FLERR ` —
and follow the true MOVE path (`0x39 -> 0x8BCD -> 0xB8DA`) plus the separate
`0x3A -> 0xABD2` path to find the physical device and its address layout. With
the framing now known, that is a bounded search, and it is still purely static.
