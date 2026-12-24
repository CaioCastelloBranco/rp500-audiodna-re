# GSP1101 CAB_TYPE selection — value cell, setter, and what starts the stream

**Date:** 2026-12-01. **Image:** C63 corrected flat (`c63_flat.bin`).
**Source:** agent report `agent_gspcab_report.md`; key facts re-read here.

---

## 1. The value cell and the setter

`CAB_TYPE` is index **22** of the 176-name table at bank 8 `0xE8EC`. Its value
lives in a contiguous 176-byte XRAM array at **`0x2D7E`**, so index 22 is
**`0x2D94`**.

The UI setter is bank 9 **`0xDFE5`** (body `0xE000`). It reads the parameter
number from descriptor bytes `+9/+10`, then:

```
E01F: CLR C
E020: SUBB A,#51h        ; subtract 0x1651 (low)
E024: SUBB A,#16h        ;             (high)
E02E: CLR C
E02F: SUBB A,#B0h        ; reject if index >= 0xB0
E044: ADD A,#7Eh
E049: ADDC A,#2Dh        ; destination = 0x2D7E + index
E04E: MOVX @DPTR,A
```

So parameter number **`0x1667`** (`0x1651 + 22`) is CAB_TYPE and writes
XRAM `0x2D94`. Verified byte-for-byte.

## 2. No `index == 22` special case

A scan for `CJNE A,#16h` (`B4 16`) over the whole image finds exactly one hit,
bank 7 `0x3DC2`; the surrounding bytes are a data table (the disassembly is
nonsense), not code. Setting CAB_TYPE therefore goes only through the generic
store above.

## 3. What actually starts the user-cab stream

**Setting CAB_TYPE does not start the stream.**

- The enqueue primitive is bank 15 **`0xC435`** (mirror bank 14 **`0xCE62`**).
  It has a hard-coded `base == 0x1483` branch:

```
C43B: MOV A,46h ; ADD A,#40h ; ... ; MOVX A,@DPTR
C447: XRL A,#3Fh ; JNZ ...
C44B: MOV A,#83h ; CJNE A,46h,...
C450: MOV A,#14h ; CJNE A,45h,...
```

  and increments the ring count `0x14C3` at `0xC4D0` (`0xCF08` in bank 14),
  plus `0x14C4` and `0x14C7`.
- Its callers are the DSP packet builder (`b14:D986…`) and the DSP setup
  block, **not** the parameter writer.
- `IRAM 0x19 = 1` is written only at `0xD542` / `0xDAB7`. `0xD51B` (the stream
  arm) has one caller, `b15:CF6D`, in the DSP boot path. No literal length is
  stored to `0x14C3` / `0x2704` / `0x2705`.

So the block pump is fed by the DSP packet/setup path; the user-cab record is
not enqueued by the CAB_TYPE write. Where the stored user record is read into
the ring is **not demonstrated**.

## 4. The `< 25` rule and the value encoding

Bank 0 **`0xCF6D`** (and its duplicate `0xD71C`) reads the CAB_TYPE cell:

```
CF6D: MOV DPTR,#2D94h ; MOVX A,@DPTR
CF71: CLR C ; SUBB A,#19h
CF74: JNC CF7E          ; cab >= 25 -> 0
CF76: MOV DPTR,#2E2Bh ; MOV A,#1 ; MOVX @DPTR,A
```

The full rule (from `0xCF3F`) applies when `0x2E2B >= 100` and the amp type
(`0x2D91`) is not `0x34`/`0x35`. A `cab < 25` test only makes sense if the cell
holds the **name index 0..27** (`25 = DIRECT`, `26 = DREAD AC`,
`27 = JUMBO AC`), not the DSP id `570..626`. This is strong evidence for the
`0..27` encoding, though the exact write site that stores the value remains
untraced.

## 5. Display tables

| Address (bank 5) | Entries | Content |
|---|---:|---|
| `0x6FED` | 22 | short factory labels (`CHAMP 1X8` …) |
| `0x7035` | 22 | long factory labels (`DELUXE REVERB 1X12` …) |
| `0x7021` | 32 | `USER 1..10` + the 22 long labels |

The menu opens `0x6FED` / `0x7035` (`09 6B <ptr>`), never `0x7021`; there is no
32→44 mapping table. The internal 44-name list remains bank 11 `0xEC25`.

## 6. Reproduce

```python
import os
d = open(os.path.join(os.environ["TEMP"], "opencode", "c63_flat.bin"), "rb").read()
b0, b5, b9, b15 = (d[k*0x10000:(k+1)*0x10000] for k in (0, 5, 9, 15))
assert b0[0xCF6D:0xCF72] == bytes.fromhex("90 2d 94 e0 c3")
assert b15[0xC43B:0xC452] == bytes.fromhex("e5 46 24 40 f5 82 e4 35 45 f5 83 e0 64 3f 70 2e 74 83 b5 46")
assert b9[0xE01F:0xE023] == bytes.fromhex("c3 94 51 ff")
```
