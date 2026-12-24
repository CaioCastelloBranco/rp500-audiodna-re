# RP500 DSP driver — bank 15

**Status:** Phase 1, bank 15 only. Static analysis; nothing was flashed.
**Image:** `rp500_v20.bin` (`718fda7d…fa11`), bank 15 slice `a4ec3512…c9d3`.
**Evidence:** `05_evidence/2026-12-01_phase1_bank15.md`.
**Tests:** `audit_claims.py` §12b, `prove_claims.py` C9.

This page documents the two code paths that write the DSP data port `0xD070`,
and the handshake that gates them. It supersedes the one-line description in
`ALL_WE_KNOW.md` §4 ("`0xD06E` status") with the bit-level mechanism.

---

## 1. The two paths into `0xD070`

| Path | Entry | Source | Destination | Length |
|---|---|---|---|---|
| Register copy | `0xB864` / loop `0xB86A` | code `0x2CBB + i` | `0xD000 + i` | fixed **113**, skip `i = 0x59` |
| Descriptor stream | `0xBDE7` → `0xBE00` | code `0x2E3B + n` | `0xD070` | **no host limit** |

The first is a bulk register initialisation. The second is byte-at-a-time and
is the one that carries the 24-byte parameter descriptor.

Both write `0xD070`: the copy reaches it as its last byte (`0xD000 + 0x70`), the
stream writes it directly. This is the "three mechanisms" result of C4, now with
the exact loop bounds.

## 2. The 113-byte register copy

```
0xB864  idx = 0
0xB86A  while idx < 0x71:                 ; 113 bytes
            if idx != 0x59:               ; one register is skipped
                XDATA[0xD000 + idx] = CODE[0x2CBB + idx]
            idx++
0xB8A2  … post-copy poke of 0xD020 / 0xD05A
```

- The table is byte-identical in bank 14 (`0x2C80`) and bank 15 (`0x2CBB`).
- The destination is built with `ADDC A,#0xD0`, so a constant-`DPTR` scan does
  not see it. That is why it was originally missed.
- The last index is `0x70`, i.e. `0xD070`. The block therefore ends on the data
  port, not on a separate register.

## 3. The descriptor stream

### 3.1 State

| Storage | Role |
|---|---|
| XRAM `0xFF24` / `0xFF25` | 16-bit stream index (high / low), seeded `0xFFFF` so the first `++` wraps to 0 |
| IRAM pointer at `0x38` | points at a 16-bit **stall** counter (not the stream index) |
| IRAM `0x2E` | last accept bit |
| IRAM `0x2F` | last `0xD06E` sample |
| IRAM `0x30` | previous `0xD06E` sample |
| `0xFDFC` bit 0 | stream enable latch, echoed to `0xE000` |

### 3.2 Control flow

```
; stop  (0xBDE7)
0x38 -= 2 ; zero the two bytes [0x38]          ; clear stall counter
0xFDFC &= ~1 ; 0xE000 = 0xFDFC                 ; stop command

; arm   (0xBE00, reached by fall-through)
R7 = 10 ; LCALL 0xD437 ; LCALL 0xDBB3          ; delay / DSP ready sequence
0xFF24 = 0xFF25 = 0xFF ; 0x2E = 1              ; index := 0xFFFF, accept := 1
0x2F = 0xD06E                                  ; first sample
0xFDFC |= 1 ; 0xE000 = 0xFDFC                  ; start command (= 0xC1)

wait:   (0xBE24 / 0xBE44 / 0xBE29)
   0x30 = 0x2F ; 0x2F = 0xD06E
   if ((0x30 ^ 0x2F) & 0x04):  goto send       ; bit 2 = change strobe
   stall++ ; if stall >= 0x7FF8: goto abort
   goto wait

send:   (0xBE4C)
   stall = 0
   if !(0x2F & 0x08): goto nobyte              ; bit 3 = byte available
   0x2E = 0xD070 & 0x01
   if !0x2E: goto wait                         ; bit 0 = accept
   index++ ; goto pump

nobyte: (0xBE73)
   if 0x2E: index++ ; goto pump
   0xFF24 = 0xFF25 ; 0xFF25 = 0xD070           ; resync from the port
   goto pump

pump:   (0xBE97 / 0xBEA8)
   DPTR = 0x2E3B + index
   A = CODE[DPTR]                              ; MOVC
   0xD070 = A
   goto wait

abort:  (0xBEB0)
   INC 0x38 ; INC 0x38 ; RET                   ; unwind two pointer slots
```

The generated table in `05_evidence/2026-12-01_bank15_dsp_access.tsv` lists
every constant-`DPTR` access in the bank, including these sites.

### 3.3 The descriptor

The first 24 bytes at `0x2E3B` (identical at bank 14 `0x2DC2`):

```
c9 12 12 34 12 10 00 09 01 01 0c 50 0a 20 01 00 12 ab 02 0a ed 02 00 1f
```

The host has **no length cap**: after the descriptor it continues into the code
at `0x2E53` (`E6 …`). The archived uCsim capture shows exactly that — 24
descriptor bytes, then `0xE6`, then code.

**Consequence.** The only things that can end a transfer are (a) the DSP's own
decode of the block, or (b) the stall abort. The host cannot know a length. So
the DSP must derive it from the bytes it receives.

### 3.4 The bank-14 twin

Bank 14 carries the same state machine at different addresses:

| Role | Bank 14 | Bank 15 |
|---|---|---|
| configuration table | `0x2C80` | `0x2CBB` |
| descriptor | `0x2DC2` | `0x2E3B` |
| stream entry | `0x99E8` → `0x9A32` | `0xBDE7` → `0xBE24` |
| per-byte accept | `0x9A5A` | `0xBE4C` |
| pump (`MOVC` + store) | `0x9AB6` → `0x9ABB` | `0xBEA8` → `0xBEAC` |
| stall abort | `0x9ABE` | `0xBEB0` |
| command | literal `0xC0` (ready, `0x9A01`), `0xC1` (start, `0x9A26`) | `0xFDFC \| 1` / `& ~1`, which resolve to the same pair |

The 24-byte descriptor is byte-identical between the two banks and the two
113-byte tables are identical too. Only the surrounding code differs: bank 14
polls with a bounded loop of `0xC0` writes before arming, bank 15 uses
`LCALL 0xD437` / `LCALL 0xDBB3`.

This is the strongest available confirmation that the stream is a **platform
routine**: two independent copies, same data, same handshake.

## 4. What this establishes

1. The handshake is **three bits, not one status byte**:
   `0xD06E` bit 2 = change, `0xD06E` bit 3 = byte available,
   `0xD070` bit 0 = accept (read back).
2. `0xD070` is **bidirectional** in this path — it is both the data port and the
   accept input.
3. The stream index is XRAM `0xFF24/0xFF25`; the `0x38`-pointed counter is a
   **stall watchdog**, compared against `0x7FF8` (C2, unchanged).
4. The 113-byte copy is a separate initialisation path, with bound `0x71` and
   index `0x59` skipped, both re-derived by test.
5. Arm and stop commands are `0xFDFC | 1` and `0xFDFC & ~1`, echoed to `0xE000`.
6. The resulting command byte is `0xC1` (start) / `0xC0` (stop), not the `0xA0`
   stated in the original handoff. No RP500 build (v1.2, v1.4, v2.0, updater
   `.data`) contains a literal `0xA0` write to `0xE000`; the `0xA0` near bank 15
   `0xD6B7` targets `0xD01F`. See C10.

### 4.1 There is no per-cab descriptor selection

The builder is **start-up only and fixed** (agent report `agent_desc_report.md`):

- `0xB7C3` has exactly three call sites (`0x8A9D`, `0x8B04`, `0xCBF0`) and
  `0xBDE7` exactly three (`0x8AB3`, `0xCC03`, `0xCC13`), all inside the two
  start-up routines (`0x89D2`, `0xCBC4`).
- `0x2E2C` is indexed once, with index 0: the prologue zeroes the 16-bit local
  and the bound check compares it with 1; `0x2E2C[0] = 0xD000`.
- The 24-byte descriptor and the 113-byte register image each occur **exactly
  twice** in the 1 MiB image — the bank-14 and bank-15 copies of the same
  driver — not once per cabinet.
- `CAB_TYPE` is parameter **index 25** of the 104-entry name array at bank 6
  `0xC563`; its value (`570…626`) is a cabinet id, not an index into any DSP
  table.

So changing the cabinet cannot re-send a different descriptor: the RP500 sends
one fixed DSP initialisation and selects voicing later as an ordinary parameter.
The port must **add** a stream, not swap a per-cab blob.

## 5. What this does **not** establish

- **Whether the DSP consumes a variable-length block.** This is the project
  gate. The host would happily push any length; whether the DSP accepts and
  convolves it is a bench measurement (or a bus capture), not a disassembly
  result. "Not demonstrated" — not "impossible".
- **The meaning of descriptor byte 0 (`0xC9`).** It could be an opcode, a count,
  or a field tag. Nothing in the host code branches on it; the host only reads
  and forwards.
- **Whether `0xD06E` bit 3 is literally "RX ready".** It is the simplest reading
  of the `JNB` -> no-byte path, but it is an inference from control flow.
- **The `nobyte` resync semantics.** `0xFF24 = 0xFF25; 0xFF25 = D070` is what
  the instructions do; why the DSP would drive the index this way is not known.

## 6. The gate, restated usefully

Because the host has no length field, the decisive observable is the DSP's
**accept behaviour after byte 24**. A capture of `0xD06E`/`0xD070` around the
descriptor boundary answers the whole question:

| Observation | Reading |
|---|---|
| bit 3/bit 0 stop after ~24 bytes | fixed-length descriptor; the port needs a different DSP command, not just a longer stream |
| the DSP keeps accepting | the port can reuse this exact routine with a new source and a terminator/length convention |

That is a cheaper experiment than a full firmware port, and it does not require
modifying the unit's flash.

## 7. Address index

| Address | Meaning |
|---|---|
| `0xB864` | copy reset (index = 0) |
| `0xB86A` | copy loop head |
| `0xB872` | bound test against `0x71` |
| `0xB87A` | skip test against `0x59` |
| `0xB88F` | destination build `0xD000 + idx` |
| `0xB8A2` | post-copy poke |
| `0xBDE7` | stop: clear `0xFDFC` bit 0, echo `0xE000` |
| `0xBE00` | arm: index `0xFFFF`, set `0xFDFC` bit 0, echo `0xE000` |
| `0xBE24` | wait loop |
| `0xBE2B` | bit-2 change test |
| `0xBE4C` | per-byte accept |
| `0xBE54` | bit-3 availability test |
| `0xBE57` | read `0xD070`, test bit 0 |
| `0xBE73` | no-byte / resync path |
| `0xBE97` | pump: build `DPTR = 0x2E3B + idx` |
| `0xBEA8` | `MOVC` + store to `0xD070` |
| `0xBEB0` | stall abort |
| `0x2CBB` | 113-byte register table (bank 15) |
| `0x2E3B` | 24-byte descriptor (bank 15) |
