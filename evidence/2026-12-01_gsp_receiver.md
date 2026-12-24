# GSP1101 `0x7A`/`0x73` receiver — the old negative was a search artefact

**Date:** 2026-12-01. **Image:** C63 corrected flat (`c63_flat.bin`).
**Source:** agent report `agent_gsp73_report.md`; the chain below was re-read
byte-for-byte here.

---

## 1. Why the earlier search missed it

The command byte is never an immediate. It is the switch variable of a C51
`switch`, dispatched by the `?C?CCASE` helper. The table lives at **bank 3
`0xEC05`** (helper `0x1B27`, entered from `0xEC02`), with the same
`<handler_hi, handler_lo, case>` layout as the RP500 table:

- 31 cases, `0x01`–`0x7F`.
- default marker at `0xEC62` → handler `0xED28`.
- **`0x7A` → `0xEC96`** (`12 F8 59` = `LCALL 0xF859`).
- **`0x73` → `0xED02`** (`12 07 E5` = `LCALL 0x07E5`).

A literal `XRL A,#73h` (`64 73`) does exist at bank 3 `0xEBBF`, in the pre-check
that lets `0x73`/`0x74` skip the normal validation. Scanning for `MOV A,#7Ah`
could never find the dispatch.

## 2. `0x7A` data path — bank 3 `0xF859`

```
F859: LCALL 0431 ; MOV DPTR,#147F ; store byte
... four bytes -> XRAM 0x147F..0x1482          ; 32-bit address, BE
F879: MOV DPTR,#0008 ; LCALL 1A9A              ; 16-bit length into 0x0008..
F883: ... -> XRAM 0x000A, 0x000B
F893: MOV DPTR,#1480 ; MOVX A ; SUBB A,#0Fh    ; address byte 1 = space
F89A: JC F89F ; else error 0x0C                 ; reject space >= 0x0F
F89F: MOV DPTR,#1480 ; MOVX A ; XRL A,#05h
F8A5: JZ F8AA ; else LJMP F966                  ; space 5 = the user-data space
```

So the frame carries `<addr32 BE><len16 BE><data>`; the address's second byte
is the **space**, and `0x05` selects the user-data space. The write target is
space `0xE0 | space` = `0xE5` at `addr[15:0]`, with a read-back verify
(agent-traced; the per-byte compare is the `0x0C` error path).

## 3. `0x73` commit path — bank 3 `0xED02`

```
ED02: LCALL 07E5
07E5: MOV DPTR,#DD2Ch ; LJMP 027Ch      ; far-call into bank 0
DD2C: store payload byte 0 at XRAM 0x338C
      ADD A,#FE / #FD / #F5 / #E0 / #2F ; sub-opcodes 02/05/10/30/01
      0x30 -> 0xDE60
DE60: LCALL 0431 ; store byte -> 0x338C
      XRL A,#01h ; JNZ -> return 0       ; expects 0x01
      ... cabIdx -> R7, flag -> R5
      -> bank 10 0x9D8D                  ; 0x7E ACK, then store/copy
```

`0x9D8D` sends the `0x7E` ACK and then, per the agent trace, refreshes space
`0xE6` and copies the committed `0xE5` image into it (10 slots × `0x800` =
`0x5000` bytes) in 32-byte blocks; flag 1 also rebuilds the record directory
and hard-resets. **The exact `0x5000` copy loop was not re-verified here**; the
byte-verified part is the dispatch and `0xDE60`'s `== 1` check.

## 4. Store primitive (agent-traced)

Runtime service pointers in XRAM — `0x3276` write, `0x3263` read, `0x3265`
refresh, installed by bank 15 `0xDA61` — are called under `SFR 0x8E |= 2` and
land on bank 2 `0xF0B2` / `0xF12A` / `0xF000`. `0xF0B2` writes a byte to a
descriptor-named data register and sets bit 0 of a status/control register: a
**memory-mapped controller window** (CPLD), not internal-flash IAP and not
bit-banged SPI. This is agent evidence; the CPLD window is not independently
identified here.

## 5. Playback — still not demonstrated

There is no proven store → DSP-stream link:

- Only three sites build `0x2603 + 3 + offset`.
- **0 of 82** storage-service call sites lie in a function touching
  `0x2603`/`0x2704`/`0x2705`/`0x1483`/`0x14C3`/`0x14C5`.
- The `0x1483` enqueue primitive is called by the DSP packet builder/setup, not
  by the storage service (see `2026-12-01_gsp_cab_trigger.md`).

So the upload/store half is mapped; the "select a user cab → read it back →
stream it" half is **not**.

## 6. Reproduce

```python
import os
d = open(os.path.join(os.environ["TEMP"], "opencode", "c63_flat.bin"), "rb").read()
b3 = d[3*0x10000:4*0x10000]
assert b3[0xEC96:0xEC99] == bytes.fromhex("12 f8 59")   # 0x7A -> 0xF859
assert b3[0xED02:0xED05] == bytes.fromhex("12 07 e5")   # 0x73 -> 0x07E5
assert b3[0xF859:0xF85C] == bytes.fromhex("12 04 31")
assert d[0x07E5:0x07EB] == bytes.fromhex("90 dd 2c 02 02 7c")
```
