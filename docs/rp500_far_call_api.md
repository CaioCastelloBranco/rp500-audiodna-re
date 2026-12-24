# RP500 far-call API and the service bank

**Status:** Phase 2/3, corrected 2026-12-01. Static analysis; nothing flashed.
**Image:** `rp500_v20.bin`.
**Tools:** `04_analysis_scripts/far_call_targets.py`, `bank15_report.py`,
`bank_inventory.py`, `splice_bank_sweep.py`.

---

## 1. Sixteen dispatchers, one per target bank

Bank 0 holds a table of **16 dispatchers** at

```
0x027C + 0x13*k          k = 0 .. 15
```

Each is the same 19-byte routine, ending in `LJMP 0x0200 + 8*k`:

```
0x027C: E5 90      MOV A,P1
0x027E: 54 0F      ANL A,#0Fh       ; caller's bank (P1 low nibble)
0x0280: C4         SWAP A
0x0281: 03         RR A             ; A = caller_bank * 8
0x0282: C0 E0      PUSH ACC
0x0284: 74 02      MOV A,#02h
0x0286: C0 E0      PUSH ACC         ; return address high byte
0x0288: C0 82      PUSH DPL
0x028A: C0 83      PUSH DPH
0x028C: 02 02 00   LJMP 0200h       ; bank-select stub for k = 0
```

`0x0200 + 8*k` is a four-byte stub:

```
75 90 F0|k 22     MOV P1,#F0h|k ; RET
```

So the dispatcher pushes the target address and the caller's return stub, selects
bank *k*, and `RET`s to the target. The target's own `RET` lands on the caller's
stub, which restores P1 and returns to the caller.

| k | Dispatcher | Stub | P1 |
|---:|---|---:|---:|
| 0 | `027C` | `0200` | `F0` |
| 1 | `028F` | `0208` | `F1` |
| 2 | `02A2` | `0210` | `F2` |
| 3 | `02B5` | `0218` | `F3` |
| 4 | `02C8` | `0220` | `F4` |
| 5 | `02DB` | `0228` | `F5` |
| 6 | `02EE` | `0230` | `F6` |
| 7 | `0301` | `0238` | `F7` |
| 8 | `0314` | `0240` | `F8` |
| 9 | `0327` | `0248` | `F9` |
| 10 | `033A` | `0250` | `FA` |
| 11 | `034D` | `0258` | `FB` |
| 12 | `0360` | `0260` | `FC` |
| 13 | `0373` | `0268` | `FD` |
| 14 | `0386` | `0270` | `FE` |
| 15 | `0399` | `0278` | `FF` |

`0x0399` is therefore the **bank-15** dispatcher, not a single universal
trampoline. `0x03AC` is a separate computed-jump helper
(`MOV A,R7 ; SWAP A ; RR A ; MOV DPTR,#0200h ; JMP @A+DPTR`), not a bank
selector.

## 2. The thunk table is 508 entries, not 95

Every bank carries the **same 508 thunks** at the same offsets
(`0x03B3`–`0x0F95`), each of the form:

```
MOV DPTR,#target
LJMP <dispatcher>
```

Example, bank 7:

```
0x0B4B: 90 D8 AD   MOV DPTR,#D8ADh
0x0B4E: 02 03 99   LJMP 0399h       ; bank 15
```

The offset→target map is identical in all 16 source banks; only the dispatcher
selector differs per thunk. The surface splits by target bank as follows:

| Target bank | Thunks | Distinct targets |
|---:|---:|---:|
| 0 | 16 | 1 |
| 1 | 16 | 1 |
| 2 | 16 | 1 |
| 3 | 384 | 24 |
| 4 | 688 | 43 |
| 5 | 2,336 | 146 |
| 6 | 592 | 37 |
| 7 | 1,888 | 118 |
| 8 | 0 | 0 |
| 9 | 160 | 10 |
| 10 | 16 | 1 |
| 11 | 160 | 10 |
| 12 | 0 | 0 |
| 13 | 0 | 0 |
| 14 | 336 | 21 |
| 15 | 1,520 | 95 |
| **Total** | **8,128** | **508 (bank, target) / 502 offsets** |

Banks 8, 12 and 13 are not reached by a far-call thunk at all. The 508
(bank, target) pairs collapse to 502 distinct offsets because six offsets are
shared by two target banks.

## 3. The 95-entry bank-15 API

The **95 distinct targets reached through `0x0399`** run in **bank 15**. Each is
referenced from all 16 source banks: 95 × 16 = 1,520 thunk sites. These are the
service-bank API, and they are what earlier notes meant by "the 95 entry
points". The number is right; the description "every bank carries 95 thunks" was
not — it carries 508, of which 95 select bank 15.

This is a genuine reachability gap in a per-bank sweep: **52 of the 95 targets
were missing** from the bank-15 function map (43 were already present). Seeding
them is what produced the API analysis below. The current deterministic bank-15
inventory has **497 entries / 416 logical functions**.

### Reconciliation of the dispatcher correction

The DSP-API agent observed that thunks such as `04D9`, `0515`, `051B`, `0B7B`,
`0F11` and `0F17` use `LJMP 0x02DB` / `LJMP 0x0301`, not `0x0399`. That is
correct: `0x02DB` is bank 5 and `0x0301` is bank 7. But those thunks are not part
of the 95 — the 95 were enumerated specifically as the `LJMP 0x0399` subset, and
`0x0399` selects bank 15. So "all 95 run in bank 15" stands; what needed fixing
was the claim that *the whole thunk block* uses `0x0399`.

## 4. Why bank 15: the service bank

The 95 exports include the DSP driver (`0xB8xx`–`0xBExx`) and the preset
services. `0xD8AD`, reached from bank 7 via message `0x3A`, is a **DSP-mailbox command emitter**,
not a storage driver:

```
bank 7  0x3A    message 0x3A (DSP-mailbox command, not MOVE_PRESET)
bank 7  0x0B4B  thunk: MOV DPTR,#D8AD ; LJMP 0399
bank 15 0xD8AD  pushes 0x10 / 0x5E / 0x05 / [arg] through B8C6/B8E3/B8E8
```

`B8E8` maintains a 32-byte ring at XRAM `0x31:0x32 + 4..` with an XOR checksum,
toggles status at `+0x26/+0x27`, and polls `E800` bit 7; `B8C6` sets `0x40` in
the control cell and sends `0xF0`. `0xD8AD` then clears `0x31:0x32+0x34/0x35`.
So the bone is a framed command channel to the far side, **not** a flash
routine. The preset store may still sit behind that channel; the earlier
"storage entry" label was wrong and the storage path is being re-traced
(`rp500_storage.md`, storage agent report).

## 5. What the 95 touch

Classified from the refreshed inventory
(`05_evidence/2026-12-01_far_call_api_targets.tsv`):

| Group | Count |
|---|---:|
| Touch the DSP window (`0xD000`–`0xDFFF`) | **3** |
| Write the command ports (`0xE000`–`0xE8FF`) | **7** |
| Carry a Keil name | 0 |
| Still missing from the map | 0 |

The DSP-facing entries:

| Target | Size | Access |
|---|---:|---|
| `0x9D44` | 455 | **reads `D05A` only** (polls bit 5 in a four-way handshake loop) |
| `0xD4CD` | 72 | writes `D02A`, `D02C` |
| `0xD6B4` | 66 | writes `D01F`; command writes `E000 E200 E400 E600` (also `EE00`, `FDF0`, `FDFC`); runs `D1B6/DFEF/CBC4/C953`, calls the bank-7 thunk `0F11`, then loops forever on the bank-5 thunk `0F17` — a mode entry, not a returnable function |

The seven command-port writers are `99A1`, `B0B2`, `B466`, `CF83`, `D62E`,
`D671` and `D6B4`; all write `E000`, with `D6B4` adding `E200/E400/E600`.

`D6B4` is the clearest illustration of the dispatcher model: a bank-15 entry
that hands control to bank 7 (`0F11` → `LJMP 0x0301`) and then loops on a bank-5
call (`0F17` → `LJMP 0x02DB`).

`0xB8E8` reads `E800` bit 7 (`0xB91A: MOV DPTR,#E800 ; MOVX A,@DPTR`) but does
**not** write it.

### 5.1 DPTR correction (stale-DPTR artefacts removed)

`bank15_report.py` used to keep a constant DPTR across `MOV DPL,...` /
`MOV DPH,...`, so any later `MOVX` was attributed to the last constant pointer.
It now invalidates the pointer on those writes. Regenerating the bank-15 tables
changed 19 rows; the material ones:

- `0x9D44`: the `D05B` read/write entries were stale; only `D05A` remains.
- `0xB8E8`: the `E800` **write** was stale (it is the computed write at
  `0xB940`); the genuine `E800` access is the read at `0xB91D`.
- `0xAB02`/`0xAB5E`: the `D020` access belongs to a 14-byte function `AB5E`
  carved out of the block, which is why the bank-15 row count moved 496 → 497.

The fix is conservative: writing only `DPL` also discards a known `DPH`, so
some `0x??xx` page information is lost. It changes no DSP classification here,
but a page-preserving variant would be a future refinement.

## 6. Cross-product: RP1000

RP1000 v1.2 uses the same 16-dispatcher design and the same 95-entry bank-15
surface. Two differences matter:

- **Not the same binary.** The 95 bank-15 target addresses share **zero**
  entries with the RP500's 95 — a relinked build, not a copy.
- **Bank storage is staggered.** In the RP1000 file the `MOV P1,#F0h` stub sits
  at bank offset `0x1F8 + 8k` in bank *k* (RP500: `0x200` in every bank), i.e.
  each bank body is stored eight bytes late. The enumerator needs per-bank
  calibration for RP1000; a single global `--file-offset` is not sufficient.

The earlier table here ("95 thunks per bank") inherited the same undercount as
the RP500 text; it should be read as "95 bank-15 targets", not "95 thunks".

## 7. Reproduce

```powershell
python 04_analysis_scripts\far_call_targets.py ^
  --inventory 05_evidence\2026-12-01_rp500_inventory.tsv ^
  --classify-out 05_evidence\2026-12-01_far_call_api_targets.tsv ^
  --all-out 05_evidence\2026-12-01_far_call_surface.tsv

# bank-15 tables after the DPTR fix
python 04_analysis_scripts\bank15_report.py "%TEMP%\opencode\ghidra_bank15_dump2.log" ^
  --prefix 2026-12-01_bank15

# refresh only bank 15 of the inventory, then splice it back
python 04_analysis_scripts\bank_sweep.py --image rp500_v20.bin --banks 15 ^
  --far-call-service-bank 15 --out "%TEMP%\opencode\b15_sweep.tsv" --keep-logs
python 04_analysis_scripts\bank_inventory.py --image rp500_v20.bin --banks 15 ^
  --out "%TEMP%\opencode\b15_inventory.tsv"
python 04_analysis_scripts\splice_bank_sweep.py ^
  --inventory 05_evidence\2026-12-01_rp500_inventory.tsv ^
  --sweep "%TEMP%\opencode\b15_inventory.tsv" --bank 15
```

The full thunk map is `05_evidence/2026-12-01_far_call_surface.tsv`
(`source_bank, thunk_offset, target, target_bank`).

## 8. Next

1. Name the seven `E000` writers; are they one command register with different
   payloads, or seven distinct commands?
2. Follow `0xD6B4` into `D1B6/DFEF/CBC4/C953` — the only API entry that writes
   `E200/E400/E600` and does not return.
3. Build the per-bank-calibrated RP1000 map and compare the 95 API entries
   function-by-function, not address-by-address.
