# DSP gate — does the RP500's AudioDNA2 accept a variable-length block?

> **Parent note (2026-12-01).** Re-verified here: exactly two `0xD070` stores
> (b14 `0x9AB7`, b15 `0xBEA9`), the patch immediates (b15 `0xBE9F`=3B,
> `0xBEA3`=2E), bank 15 `0xE100` free, and the bridge source `0x2E53` =
> `E6 06 25`. The V0/V2/V3 `.bin` hashes reproduce exactly. The
> `--list-patch` "changed file offsets" summary had a double-base display bug
> (`0x1EBE9F` for `0x0FBE9F`); fixed in the script. The three-case 3000-run
> harness reproduces the PASS: `open` 1650 bytes, `stop24` 48 = 2×24 (exit
> `0xBEB0`, return `0x8AB6`), `full` 1072 = 2×536 with the payload in order.
> The `+0xF5` variant also passes at 3000 runs: 1074 = 2×537, the `0xF5` lands
> at stream index 536, payload 512/512, exit `0xBEB0`, return `0x8AB6`. (At 300
> runs the firmware has not reached the stream and nothing is captured, so the
> documented 3000 is the correct invocation.)

**Scope:** static analysis + simulator only. Nothing was flashed, no device was
touched. This report resolves what can be resolved without hardware, states
plainly what cannot, and leaves a bench experiment that a careful
non-specialist can run.

**Labels used throughout**

| Tag | Meaning |
|---|---|
| **[STATIC]** | read out of the shipped image `rp500_v20.bin`; re-derivable |
| **[SIM]** | measured in uCsim with the real firmware executing |
| **[INFERENCE]** | follows from the above by argument, not by observation |
| **[PROPOSED]** | design, not executed |
| **[UNKNOWN]** | no artifact answers it |

**Short answer.** The gate is still open, but it is now narrower and the
experiment is cheap and reversible *if* an external flash recovery path exists.
The existing "DSP model" is an unconditional acknowledgement generator: it
cannot answer the question, and the previous harness result ("the host keeps
sending") does not mean the DSP keeps accepting. New in this report: the patch
that carries the experiment needs **no new code** (two immediate bytes and a
data table), a simulator harness that proves that patch, a measured failure
mode for a DSP that says "no", and an explanation of why the previous
candidate bricked the unit.

---

# 1. What the existing simulator assets actually emulate

## 1.1 The tool

`uCsim 0.8.15`, `s51.exe` from SDCC (`C:\Program Files\SDCC\bin`), invoked as
`s51 -t 52 -X 12M bank00.hex`. That is a **CPU-accurate 8051 core** with 64 KB
code and 64 KB XRAM. It is not an RP500 emulator; it is an 8051 with scripts
bolted on.

| Harness | File | What it adds |
|---|---|---|
| reset walk | `rp500_ucsim_run.py` | runs one bank from reset, no peripherals |
| bank switching | `rp500_ucsim_banks.py` | see 1.2 |
| "DSP present" | `rp500_ucsim_dsp.py` | toggles `0xD06E` on writes to `0xE000` / `0xFDFC` |
| stream capture | `rp500_ucsim_stream.py` | the above + `0xD070` + a byte capture |
| end-to-end toolchain | `ucsim_check.py` | compiles a C reference with SDCC and compares |

## 1.2 Bank switching is emulated by breakpoints, not by a bank latch

The firmware selects a flash bank by writing the bank number into P1's low
nibble (`MOV P1,#0F0h|k`). uCsim has no memory-write hook, so the harness puts
a breakpoint on the instruction *after* every such `MOV` and attaches
`file "bankNN.hex"`, which loads that 64 KB body into the simulator's code
space. Each bank therefore plays at address `0x0000` in its own turn.

That is faithful for *control flow* and for anything the code computes itself.
It is **not** faithful for: cross-bank pointers, the 8051's real P1 latch
value, interrupt latency, or anything that depends on two banks being visible
at once.

## 1.3 The "DSP model" is three expressions

The whole AudioDNA2 model, in `dspstream.cmd` / `rp500_ucsim_dsp.py`:

```
fill xram 0xd0ff 0xd0ff 0x01                     ; "byte accepted" cell
break xram w 0xe000
 commands N expression xram[0xd06e]=(xram[0xd06e]^4)|8   ; command -> status changes
break xram w 0xd070
 commands N expression xram[0xd06e]=(xram[0xd06e]^4)|8   ; data    -> status changes
```

plus a **simulator-only** patch of two `MOV DPTR,#0D070h` instructions
(bank 15 `0xBE57`, bank 14 `0x9A65`) to read the scratch cell `0xD0FF`
instead, because a flat XRAM cell cannot be both the port's write register and
its read register.

So the "DSP" is: *any write is acknowledged, always, forever*. There is no DSP
core, no instruction memory, no coefficient memory, no audio, no sample clock,
no SDRAM, no handshake state machine, and no notion of a block.

| Question | Does the harness answer it? |
|---|---|
| Does the firmware reach the stream and where does it stop without a DSP? | yes |
| Which bytes does the host push, in which order? | yes |
| Does the host have a length field or a terminator? | yes — it has neither |
| Does the DSP accept byte *n*? | **no** — it accepts every byte |
| Does the DSP convolve? | **no** — there is no DSP |
| Would a real DSP stop at 24 bytes? | **no** — the model cannot say "no" |

## 1.4 What the archived logs actually show

| Asset | Content | Reading |
|---|---|---|
| `2026-11-11_ucsim_dspmodel.log` (2.8 MB) | 6,000-run script, `0xE000`-only ack | the firmware leaves the status poll once *something* changes the status; nothing about data |
| `2026-11-11_ucsim_dspstream.log` (1.3 MB) | 3000-run stream capture | first 24 bytes = the descriptor |
| `2026-11-11_ucsim_dspstream_long.md` | distilled 120,000-run capture (51 MB log) | 118,650 bytes pushed; byte 25 onward is **code** (`0xE6 …`), last 16 bytes `0xFF` |

The correct reading of the long capture is *"the host has no length limit"*.
The document says so itself ("the DSP model never says stop"). It does **not**
show that a real DSP keeps accepting, and the archive's own §"What it proves"
item 2 is the only safe conclusion.

Two harness limitations worth recording, both found while building the new
script:

- **Conditions on breakpoints are ignored** in this ucsim build:
  `break xram w 0xd070 0 if (1==0)` still fires. Do not rely on `if`/`hit`
  for modelling; encode the condition inside the command's expression instead
  (that is how the new bounded model works).
- Only **one command per breakpoint**; two breakpoints on the *same* event
  address do both fire, which is the workaround.

---

# 2. Can the simulator be extended? (deliverable 2)

## 2.1 The semantic half cannot: there is no DSP microcode to simulate

Three independent facts:

1. **No DSP program exists in any artifact.** The repo has the RP500 firmware
   (8051), the GSP1101 firmware, the updaters, the `.DigBin` containers. None
   contains an AudioDNA2 instruction image, and no tool in the corpus can
   disassemble one. The README states this as the decisive unknown.
2. **The host never loads one.** [STATIC] A whole-image scan finds exactly
   **two** stores to the DSP data port (`90 D0 70 F0`): bank 14 `0x9AB7` and
   bank 15 `0xBEA9` — both the 24-byte descriptor pump. The only other write
   that reaches `0xD070` is the last byte of the 113-byte register block
   (`0xD000..0xD070`). No RP500 build ever sends a program-sized blob. So the
   RP500 cannot be installing a DSP program over this port; whatever the ASIC
   runs is factory-resident.
3. **The 8051 and the DSP are the same package.** U25 is
   `AudioDNA2 72-1002`, "main CPU + DSP; the 8051 core and the flash bus are
   inside this part" (`05_evidence/agent_storage_report.md` §1). There is no
   second chip to probe for a program either.

Modelling the DSP would therefore mean *assuming* the answer (an "accept N"
or "accept forever" or "convolve" model), and a model that answers the gate
proves nothing. **Stopping here on the semantic question is the correct call.**

## 2.2 What was extended instead: `agent_dspgate_probe.py`

The simulator *can* answer the two questions that decide whether the bench
experiment is worth running and whether it is safe:

1. **Does the patch do what the bench sheet says?** (bytes, order, length,
   exit path, no collateral change)
2. **What does the firmware do if the DSP says "no"?** (bounded stall? clean
   return? hang?)

The new probe builds the bench image and runs three DSP models:

| Case | Model | What it stands for |
|---|---|---|
| `open` | every write acknowledged | the existing harness (a control: proves the model cannot answer the gate) |
| `stop24` | acknowledges while `index < 23`, then stops | a DSP that accepts only the 24-byte descriptor |
| `full` | acknowledges while `index < len-1`, then stops | a DSP that accepts the whole block |

The bound uses the firmware's own 16-bit stream index (`0xFF24`/`0xFF25`), not
a write counter, which makes it **per stream**: the routine reloads `0xFFFF`
on every arm, so each stream gets its own budget. The expression is

```
expression xram[0xD06E] = ((xram[0xFF24]*256 + xram[0xFF25]) < K-1)
                          ? (xram[0xD06E]^4)|8 : (xram[0xD06E]|8)
```

Success criterion, stated before the run: *for every captured pass, the bytes
at `0xD070` are exactly `descriptor || payload` (with `0xF5` where the variant
has one), the stream ends exactly at the modelled bound with no extra byte, the
routine reaches `0xBEB0`, and execution resumes at the caller `0x8AB6`.*

## 2.3 Measured results [SIM]

Base `rp500_v20.bin`, 3000 uCsim `run`s, variant `zeros/512` unless noted.

| case | bytes at `0xD070` | passes | descriptor exact | payload in order | exit `0xBEB0` | return `0x8AB6` |
|---|---:|---:|---|---|---|---|
| `open` | 1650 | — | yes | yes | yes | yes |
| `stop24` | **48 = 2 × 24** | 2 | yes | (truncated at 24, as modelled) | yes | yes |
| `full` (536) | **1072 = 2 × 536** | 2 | yes | yes | yes | yes |
| `full` + `0xF5` (537) | **1074 = 2 × 537**, `0xF5` at index 536 | 2 | yes | yes | yes | yes |

`Simulator harness: PASS`.

Additional check: the **N = 0 build is a perfect null patch**. Its table is
byte-identical to stock code `0x2E3B..0x4D38` (asserted in `build()`), and the
simulator capture for it is byte-for-byte the same 1650-byte stock stream
(`C9 12 12 34 … 1F E6 06 25 09 F5 82 E4 35`).

What this establishes, and what it does not:

- [SIM] the patch emits exactly the intended bytes, in every pass, and returns
  through the stock epilogue — the host half is ready;
- [SIM] **a DSP that stops acknowledging after 24 bytes leaves the firmware
  healthy**: 24 bytes, bounded stall, `0xBEB0`, return to the caller, twice per
  boot. "Reject" is not a host hang;
- [SIM, control] under the accept-everything model the host pushes 1650 bytes
  and keeps going — which is exactly why that model cannot answer the gate;
- [UNKNOWN] what a real AudioDNA2 does with byte 25.

## 2.4 New static facts that sharpen the gate

**(a) The host's only exit is a DSP-driven timeout.** [STATIC] The wait loop
(`0xBE29`) compares two samples of `0xD06E` and requires bit 2 to change; if it
does not change for 0x7FF8 = 32,760 iterations, `0xBE42` jumps to `0xBEB0`,
which frees the two locals (`INC 38h` twice) and `RET`s. The routine has no
other exit and no length check.

**(b) So a stalled stream costs about a second.** [INFERENCE, arithmetic from
STATIC] The loop body `0xBE29..0xBE4A` is 21 instructions and 26 machine cycles
by the MCS-51 timing table. 32,760 × 26 ≈ 851,700 machine cycles; at 12 MHz /
12 clocks that is **≈0.85 s per stalled stream**. The RP500's crystal is not in
the corpus, so treat it as 0.5–1 s. Consequences: a "rejecting" DSP is
survivable but slow, and the unit's ~2 s boot is consistent with the stream
already being terminated by the DSP (twice) on stock firmware.

**(c) The S3b brick is explained, and it is not a DSP mystery.** [INFERENCE]
The flashed candidate hooked `0xBE97`, counted to 512 and jumped to `0xBEB0`
at the counter limit — i.e. it *returned early* from a routine whose length is
owned by the DSP. The unit then showed `RP500`, powered down and enumerated as
a DFU device `FFFF:FFFE`, i.e. the application never reached its USB/MIDI init.
That is the signature of cutting a handshake that the other side was still in.
It is consistent with the DSP needing the stream to run past byte 24 on the
stock build — which is also why the new patch never truncates.

**(d) The index is writable by the DSP.** [INFERENCE] The `nobyte` path
(`0xBE87..0xBE96`) does `[0xFF24] = [0xFF25] ; [0xFF25] = <D070 read>`, i.e.
the DSP can move the index through the data port when it has no byte to offer.
If so, `0xD070` is not a pure byte sink but a request/response channel, and the
descriptor stream is a DSP-driven read of code space, not a fixed 24-byte
write. This is a hypothesis, not a proof; it would explain why the host has no
length.

---

# 3. Bench design for the RP500 (deliverable 3)

The build is `05_evidence/agent_dspgate_patch.md`. It is deliberately the
smallest possible delta from stock: **two immediate bytes plus data in bank
15's free run, no new code, no changed control flow**. It also never truncates
the stream — the failure mode of the previous candidate.

## 3.1 What is being tested

Stock stream: `descriptor(24) → code bytes` with no length and no terminator.
Probe stream: `descriptor(24) → payload(N) → [0xF5] → the same code bytes`.
The only variable is the N bytes in the middle.

```
index  0..23      stock descriptor (identical bytes)
index  24..N+23   payload  (zeros / 0xFF / impulse)
index  N+24       optional 0xF5
index  …          byte-identical copy of stock 0x2E53… for ~7.9 KB
```

Everything the DSP would have seen before, it still sees; everything it would
have seen after, it still sees — unless it stops earlier.

## 3.2 Preconditions (non-negotiable)

1. **A proven way back.** The previous candidate required desoldering and
   reprogramming U26 (`SST29AL016J`, TSOP-48 0.5 mm) with an XGecu T48 /
   TL866II. The procedure, image and hashes are already in
   `09_builds/recovery_stock_1mb/TECHNICIAN_BRIEF.md`
   (`stock_1mb.bin` sha256 `718fda7d…fa11`). **Without this, the answer is
   NO-GO** — not because the probe is likely to fail, but because the last
   probe did.
2. **Stock baseline recordings** of one preset, digital (USB audio, U19
   TAS1020B) if possible, at fixed gain, with cab on and cab off.
3. **The updater can still see the unit** before starting.
4. One variant per flash; record the result before the next.

## 3.3 Why "two bytes and a table" and not a gate routine

| Approach | Boot risk | Why |
|---|---|---|
| S3b: hook `0xBE97`, stop at N, jump to `0xBEB0` | **high** — truncates a DSP-owned handshake | bricked the unit |
| patch `0x2E53` in place (pure data, no code edit) | not possible | `0x2E53` is a live 12-byte subroutine (`MOV A,@R0; INC @R0; ADD A,#09h; …`) |
| **move the source base, keep everything else** | **low** — stream identity preserved after the payload | this proposal |

The only residual risk is that the *DSP* mis-handles the payload bytes. That
risk is real but is confined to volatile DSP state: the flash holds only the
firmware, and a power cycle re-initialises the DSP from it.

## 3.4 Procedure

1. **V0 — null patch.** Build with `--payload zeros --length 0`. Flash.
   Boot, listen, change preset, change amp, power-cycle.
   *This must be indistinguishable from stock.* If it is not, stop: the
   harness (build → pack → updater → observation) is at fault, or bank-15 free
   space is not actually unused (a whole-bank checksum would show up exactly
   here) — either way the DSP is not the explanation, and no later variant can
   be interpreted.
2. **V2 — 512 zeros, no terminator.** Flash, listen, exercise presets.
3. **V3 — 512 zeros + `0xF5`.** Only if V2 is inconclusive.
4. **V4 — 128-tap unit impulse + `0xF5`.** Only if V2/V3 show something.
5. **V5 — 2048 zeros + `0xF5`** (the GSP record size). Only if V2–V4 are
   inconclusive and the unit is stable.

Between variants, restore or re-flash stock once to confirm the baseline is
reproducible.

## 3.5 Observables

| Channel | How | What "changed" looks like |
|---|---|---|
| **Audio** | same preset, same guitar/looper phrase, recorded over USB | cab stage goes silent, dull, fizzy, or distorted; expect the *amp* character to stay roughly the same, but a change there is also a result |
| **Front panel** | boot screen, preset name, buttons | screen freezes, resets, or the unit powers down (the 2.2 signature) |
| **MIDI / editor** | X-Edit or any MIDI monitor, send a program change | no response, wrong preset, or the link drops |
| **Timing** | stopwatch / phone slow-mo of the display | boot noticeably longer (>0.5 s) than stock |
| **Restorability** | re-flash stock and repeat | the change disappears → the payload caused it |

The DSP reconfiguration — and therefore the stream — is re-run when the *amp
model* changes (the cab is force-paired to the amp [INFERENCE: the three
`LCALL 0xBDE7` sites are the boot init and two re-init paths]), and at boot.
The bench loop is: **select a preset with an amp → change the amp model away
and back → listen.** That exercises the stream without a power cycle.

## 3.6 Success / failure / ambiguous

| Outcome | Reading | Next |
|---|---|---|
| V0 differs from stock in any way | harness fault | stop, fix, do not continue |
| Boot/panel/MIDI normal, audio **identical** for V0–V4 | the DSP either stopped at 24 or ignored the extra bytes | **ambiguous** — go to §3.8 (telemetry) or the bus capture in §3.9; do not call it a "no" |
| Boot normal, audio **changed** in the cab stage, and stock restores it | the DSP consumed the extra bytes in the audible path | **gate open (weak)** — the block reaches the cab engine |
| Boot normal, audio silent/fizzy, panel normal | consumed, but not in a usable format | **gate open (strong)**; format still [UNKNOWN] |
| Panel/MIDI hang, audio gone | DSP interface wedged, host alive | power-cycle; if it recovers, "this shape is rejected"; if not, restore by updater/programmer |
| Unit does not boot (2.2 signature) | host died before USB init | restore; the answer is "this shape is fatal" |

The single most important line in this table is the second one: **"identical
audio" is not a negative result.** A DSP that accepts 512 bytes into a
parameter slot with no effect sounds exactly like a DSP that refused them.

## 3.7 Rollback

1. Power-cycle; if the unit still enumerates as MIDI, flash `updater_2.3_stock`
   (embedded image is the stock `.DigBin`, verified) or `updater_2.1`.
2. If it enumerates as `FFFF:FFFE` (DFU) and the MIDI updater cannot see it,
   the documented DFU route is *unproven*; go to the external programmer.
3. Program `stock_1mb.bin` into U26 with the technician brief. Verify, reseat,
   boot, confirm `VID_1210 / PID_0016`.

## 3.8 If the result is ambiguous: a telemetry variant [PROPOSED]

The decisive datum is *the index at which the stream ended*, which the host
already holds in `0xFF24`/`0xFF25` when it reaches `0xBEB0`. A variant that
copies those two bytes into something visible would turn the gate into a
number:

- **cheap version:** write them over three bytes of the current preset's name
  buffer just before `0xBEB0`, so the front panel shows e.g. `024` or `218`;
- **safer version:** stash them in RAM and print them on the next preset dump
  over MIDI;
- **both need** a known display/name buffer address or a MIDI TX entry point,
  which this project has *not* identified. Budget: a few days of static work,
  no hardware.

Until that exists, treat "identical audio" as unanswered.

## 3.9 The alternative that touches no flash [PROPOSED]

If a capture is affordable, it is strictly better than the flash probe: no
firmware risk, and it measures the DSP's own stopping point on the *stock*
image.

- Hook the host bus of U25: `D0..D7`, `/WR`, `/RD`, and enough address lines to
  decode `0xD000..0xEFFF` (a 9-channel capture of the 8 data bits plus a write
  strobe can at least record the write data stream in order and match the
  descriptor signature).
- **First check:** does *any* cycle to `0xD0xx` appear on the pins at all? The
  8051 core is inside U25, so the port may be internal-only. One boot capture
  answers that in a minute and decides whether the rest is possible.
- If it is visible: count the `0xD070` writes between the `0xC1` arm command
  and the next `0xC0`. That number is the answer to "how many bytes does the
  stock DSP take" — 24 means the port is a fixed descriptor exchange, more
  means the DSP reads code space on demand.

Cost: a 16-channel analyzer (≈€40–80) and a way to contact 0.5 mm pins
(clip or fine probes), a few hours. Compare with: a flash probe + a TSOP-48
programmer + the risk.

---

# 4. Go / no-go decision tree (deliverable 4)

Read top to bottom; stop at the first NO.

```
G0  Do I have a PROVEN recovery path?
    (T48/TL866II + TSOP-48 0.5 mm adapter + stock_1mb.bin, or a working
     MIDI updater that has already restored this unit once)
      NO  -> STOP. Do not flash. (The last probe needed the programmer.)
      YES -> G1

G1  Is a capture affordable (16-ch analyzer + probe access)?
      YES -> do §3.9 FIRST. If 0xD0xx traffic is visible, count the writes;
             that closes the gate with no firmware change. Then stop.
      NO / traffic not visible -> G2

G2  Flash V0 (null patch). Boot, listen, presets, power-cycle.
      Differs from stock?  YES -> harness fault, or bank-15 free space is not
                                 free (checksum). STOP; the DSP is not the cause.
                           NO  -> G3

G3  Flash V2 (512 zeros, no terminator).
      Unit boots, panel + MIDI normal?
          NO  -> power-cycle; if it recovers, record "the DSP reacted but does
                 not accept this shape" and go to G6. If not, restore (§3.7).
          YES -> audio identical to the stock baseline?
                   NO  -> G5
                   YES -> G4

G4  Flash V3 (512 zeros + 0xF5), then V4 (impulse + 0xF5).
      Any audible change in the cab stage?  YES -> G5
                                            NO  -> G6

G5  Confirm attribution: restore stock (or switch the preset away and back)
    and repeat. Does the change come and go with the probe image?
      YES -> GATE OPEN. Record: which payload, which direction of change.
             Then characterise (zeros/0xFF/impulse) before any port work.
      NO  -> observation artefact. Back to G2 with better recording.

G6  Not settled by audio. Two options, in order of cost:
      (a) telemetry variant (§3.8) — turns the stream-end index into a number;
      (b) bus capture (§3.9) if not already done.
    Do NOT record "the DSP rejects a variable-length block" from G6 alone.
```

**One-line rule for the non-specialist:** if the unit still boots, still
responds to the panel and to MIDI, and sounds the same, you have learned
nothing yet — not that the DSP said no.

---

# 5. What is settled, and what is not

**Settled**

- [STATIC] The RP500 streams exactly one kind of thing to `0xD070`: a 24-byte
  descriptor read from code space, with no length and no terminator, from two
  identical copies (bank 14 `0x99E8` → `0x9A32`, bank 15 `0xBDE7`).
- [STATIC] Only two stores to `0xD070` exist in the whole image; the RP500
  never sends a DSP program.
- [STATIC] The stream is re-run at boot (`0x8AB3`) and on DSP re-init
  (`0xCC03`, `0xCC13`).
- [STATIC] The only way the host ends the stream is the DSP-driven stall
  timeout (`0x7FF8`).
- [SIM] A patch that moves the source base needs two bytes and no new code,
  and reproduces the stock stream exactly when the payload is empty.
- [SIM] A DSP that stops acknowledging at 24 bytes leaves the firmware healthy
  (bounded abort, clean return), so "no" is survivable.
- [SIM] The existing "DSP model" accepts any number of bytes; its capture
  cannot answer the gate and was never evidence for it.
- [INFERENCE] The S3b brick came from truncating the stream, not from the DSP
  refusing it.

**Not settled**

- [UNKNOWN] How many bytes the stock RP500 DSP actually takes before it stops.
- [UNKNOWN] Whether an extra 512-byte block is consumed, stored, ignored or
  rejected.
- [UNKNOWN] Whether the RP500's `72-1002` microcode implements convolution at
  all (the ASIC is the same part as the GSP's two chips, so this is a
  microcode/enablement question).
- [UNKNOWN] What descriptor byte 0 (`0xC9`) means, and whether a command byte
  (not just data) is needed to enter a block mode.
- [UNKNOWN] Whether the 8051 is fast enough to feed a block without the stall
  abort dominating (the bus is internal, so the byte rate is not visible).

**The next cheapest thing that moves the needle**, in order:

1. the stock-boot capture in §3.9 (no flash, decisive if visible);
2. V0 then V2 (§3.4), with digital recordings;
3. the telemetry variant (§3.8) if audio is silent about it.

---

# 6. Reproduce

```powershell
# what the patch is, no run
python 04_analysis_scripts\agent_dspgate_probe.py --list-patch

# the zero-payload null build (must be identical to stock)
python 04_analysis_scripts\agent_dspgate_probe.py --length 0 --list-patch

# full simulator harness, three model cases (~5 min)
python 04_analysis_scripts\agent_dspgate_probe.py --runs 3000

# the GSP-shaped variant (block + 0xF5)
python 04_analysis_scripts\agent_dspgate_probe.py --runs 3000 --terminator --cases full

# build only (writes .bin + .DigBin to %TEMP%\opencode\dspgate)
python 04_analysis_scripts\agent_dspgate_probe.py --build-only --payload zeros --length 512
```

Requires SDCC at `C:\Program Files\SDCC\bin` (`s51.exe`), as the older
harnesses do.

---

# 7. Files

| File | Role |
|---|---|
| `04_analysis_scripts/agent_dspgate_probe.py` | patch builder + uCsim harness (this report's only new script) |
| `05_evidence/agent_dspgate_patch.md` | operator patch sheet: exact bytes, variants, hashes, checklist |
| `05_evidence/agent_dspgate_report.md` | this document |
| `05_evidence/2026-11-11_ucsim_dspstream_long.md` | the pre-existing capture (read §1.4 for the correct reading) |
| `06_deliverable/rp500_dsp_driver.md` | the stream state machine in full |
| `06_deliverable/rp500_port_hooks.md` | where a port would attach |
| `05_evidence/2026-11-11_s3b_checkpoint.md` | the brick and the recovery — read before flashing anything |
| `09_builds/recovery_stock_1mb/TECHNICIAN_BRIEF.md` | the proven way back |
