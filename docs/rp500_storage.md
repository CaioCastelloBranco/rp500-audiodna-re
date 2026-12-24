# RP500 Storage — the 2 MB SST29AL016 (roadmap S2)

**Status:** corrected 2026-12-01. Static analysis; nothing flashed.
**Image:** `rp500_v20.bin`. **Evidence:** `05_evidence/2026-12-01_rp500_flash.md`,
`05_evidence/agent_storage_report.md`, `05_evidence/board/10_flash_SST29AL016J.jpg`.

---

## 1. The answer

The board has **one** non-volatile device:

**U26 = SST29AL016J70TFI02, 16 Mbit = 2 MB.**

There is no serial EEPROM, no SPI flash and no battery-backed RAM.

The firmware's update image is **1 MB** (16 × 64 KB). The other **1 MB is
outside the update map**, so it is the place user data can survive an update.

The application image contains a complete SST driver, byte-identical in banks
14 and 15:

| Role | Bank 14 | Bank 15 | Sequence |
|---|---|---|---|
| sector erase | `0x8A6A` | `0xA298` | `AA→AAAA, 55→5555, 80→AAAA, AA, 55, 30→SA`; `B0` suspend / `30` resume at `0x00BA` |
| word program | `0x8B1C` | `0xA34A` | `AA→AAAA, 55→5555, A0→AAAA, data→[R4:R5]` |
| read / copy | `0x8B94` | `0xA3C2` | `MOVC`, or `MOVX` with `D01E.2` for `F000–FFFF` |

Ten 2048-byte IRs = 20,480 B = 10 of the 32 slots in **one 64 KB sector**,
leaving **45,056 B**.

## 2. Why the earlier answers were wrong

S2's first answer — "the presets are inside the AudioDNA2" — came from a
low-XDATA census that treated **3 writes below `0xD000`** as stray. They are the
SST command addresses (`0xAAAA`/`0x5555`) and the `0x00BA` suspend cell, i.e.
the flash driver.

The replacement hypothesis (a bit-banged serial EEPROM/SPI store) is also
withdrawn: no clock/data pair exists, the busiest 256-byte window has only 5
port-bit toggles, and P1 is only the bank/bus latch.

## 3. The driver is not updater-only

The archived update log shows the **running image** accepting 4,039 × 256-byte
blocks for the whole 1 MB, and this is the only programmer in the image. It has
**zero static callers** (`LCALL`/`LJMP`/`AJMP`/`ACALL` to `0xA298`/`0xA34A`/
`0xA3C2` = 0); it is reached through runtime service pointers.

## 4. The preset service (corrected)

- `MOVE_PRESET` is `0x39 → 0x6A62 → 0x8BCD`; the handler reads a 4-byte
  src/dst header and calls `0xB8DA`.
- `RECEIVE_PRESET_PARAMETERS` is `0x2D → 0x6A5D → 0xB80C`.
- `0x3A → 0x6A67 → 0xABD2`; the `0xABD2 → 0x0B4B → 0xD8AD` branch is message
  `0x3A`, and `0xD8AD` is a DSP-mailbox emitter, not storage.
- The exact path from `0xB8DA` to the SST driver is **not yet traced**.

## 5. Still open

- The preset store's exact address range and record size.
- The indirect call edge from the preset service to the SST driver.
- Which spare P1 bit drives flash `A19` (the bank above the 1 MB map).
- The `0xFF` runs *inside* the 1 MB image (161,722 B) are **not** usable: the
  updater rewrites 548 empty blocks in segments 1–15.

## 6. Reproduce

```python
d = open("01_source_firmware/rp500_v20.bin", "rb").read()
b15 = d[15*0x10000:16*0x10000]
assert b15[0xA2B6:0xA2D8] == bytes.fromhex(
    "90aaaa74aaf09055557455f090aaaa7480f074aaf09055557455f074308c838d82f0")
assert b15[0xA37F:0xA398] == bytes.fromhex(
    "90aaaa74aaf09055557455f090aaaa74a0f08c858d84d0e0f0")
for a in (0xA298, 0xA34A, 0xA3C2):
    for k in range(16):
        b = d[k*0x10000:(k+1)*0x10000]
        for op in (0x12, 0x02, 0x01, 0x11):
            assert b.find(bytes([op, a >> 8, a & 0xFF])) < 0
```
