# DSPGATE-1 — bench patch sheet (RP500, bank 15)

**Status:** proposed. Nothing here has been flashed. Built and verified in the
simulator only (`04_analysis_scripts/agent_dspgate_probe.py`).
**Base image:** `01_source_firmware/rp500_v20.bin`
`sha256 718fda7de9206838d5e4945d7cff0c890c3573dc68c81142df23f7dab765fa11`
(stock 2.0, the same bytes as `09_builds/recovery_stock_1mb/stock_1mb.bin`).

---

## 1. What the patch is: two immediate bytes

| Offset in file | Bank:addr | Stock | Patch | Meaning |
|---|---|---|---|---|
| `0x0FBE9F` | 15:`0xBE9F` | `3B` | `00` | `ADD A,#3Bh` → `ADD A,#00h` |
| `0x0FBEA3` | 15:`0xBEA3` | `2E` | `E1` | `MOV A,#2Eh` → `MOV A,#0E1h` |

That is the whole code change. The two bytes are the low and high immediate of
the descriptor stream's source base:

```
stock : DPTR = 0x2E3B + index        (the 24-byte descriptor in bank 15)
patch : DPTR = 0xE100 + index        (our table in bank 15's free run)
```

Same instruction lengths, same registers, same branches. No jump, no call, no
new code, no exit change.

## 2. What goes at 0xE100

```
0xE100 .. 0xE117          24-byte copy of the stock descriptor at 0x2E3B
0xE118 .. 0xE117+N        payload (N bytes, ours)
[0xE118+N]                0xF5   (only in the +F5 variants)
then, to 0xFFFD           verbatim copy of bank-15 code starting at 0x2E53,
                          as many bytes as fit
```

For N = 0 the copy is `0x2E53..0x4D38` (7,910 bytes) and the table is a
byte-identical image of the stock source region `0x2E3B..0x4D38`.

The tail copy is the point: index `24+N+i` then returns the **same byte** the
stock source would have returned. The stream is therefore byte-identical to
stock from `24+N` onwards, for ~7.9 KB. The DSP's own decision to stop is the
only thing that ends the transfer — exactly as in stock.

Region budget: bank 15 `0xE100..0xFFFD` = **7,934 bytes**; the table always
fills it exactly. `0xFFFE`/`0xFFFF` are not free and are not touched.

## 3. Variants (same two patch bytes, different payload)

`python 04_analysis_scripts/agent_dspgate_probe.py --payload <k> --length <n> [--terminator]`

| # | `--payload` | `--length` | `--terminator` | stream | flat image sha256 | purpose |
|---|---|---|---|---|---|---|
| **V0** | `zeros` | `0` | no | 24 | `02b841d03ebe1abe6a49b8270767482bf0222cbd9e337974ab9e244e28e616ae` | **null patch** — must sound and boot exactly like stock |
| V1 | `zeros` | `24` | no | 48 | `17f067a0a95125bf32401e53d24812a89c42bfd822dcc38dd5aa480438e7fbf6` | one extra 24-byte record |
| V2 | `zeros` | `512` | no | 536 | `9f3bc758b3dcffad4a0c63ef0b15359b8a4abfc6a8552af995f21618a821b63c` | 512 zero "coefficients", no terminator |
| V3 | `zeros` | `512` | yes | 537 | `99d15485b221c33cc8d8d53e946c17627aa51eae759b49e4842b7ef997824470` | GSP shape: block + `0xF5` |
| V4 | `impulse` | `512` | yes | 537 | `fa02f894b3acf958b5d3cd6faeb3e0dba489fbc249ee754abf6d841b4f126aad` | 128-tap unit impulse + `0xF5` |
| V5 | `zeros` | `2048` | yes | 2073 | `3af3620b8ee719d3ab51b9a416c9ea7493f61ac8c96935183170d6c932958e56` | full GSP record size |

V0 is the gate for the harness itself: its table was checked to be
**byte-identical** to stock code `0x2E3B..0x4D38` (asserted in `build()`), so
any audible or behavioural difference after flashing V0 is not the DSP — it is
the flash/updater/observation, or bank-15 free space is not actually free.
Do not skip it.

The script also writes a `.DigBin` (via `digbin_pack.pack`) next to the `.bin`;
package it into an updater with the existing flow, exactly as the previous
candidates were (`09_builds/updater_2.x`).

## 4. What changed in the image, by the numbers

| Variant | changed bytes | where |
|---|---:|---|
| V0 | 7,760 | 2 code bytes + the copied tail |
| V2 | 7,764 | 2 code bytes + table |
| every variant | all in bank 15 | asserted; nothing leaks to another bank |

## 5. Pre-flight checklist (all must be true)

1. A **proven** way back exists: XGecu T48 / TL866II + TSOP-48 0.5 mm adapter
   + `09_builds/recovery_stock_1mb/stock_1mb.bin` (see
   `09_builds/recovery_stock_1mb/TECHNICIAN_BRIEF.md`). The previous attempt
   needed exactly this.
2. Stock audio recordings exist for the reference preset (see the report, §3.5).
3. The current unit firmware is known and the updater can still see the unit
   over MIDI/USB **before** anything is flashed.
4. Only one variant is flashed at a time; after each one, run the observation
   block and write down the result before the next flash.

## 6. Do not

- Do not add a "stop at N" gate, jump to `0xBEB0` early, or write `0xF5` as a
  *terminator of the host loop*. That is the S3b shape that bricked the unit
  (`05_evidence/2026-11-11_s3b_checkpoint.md`).
- Do not patch bank 14's twin (`ADD A,#C2h` at `0x9AAC`, `MOV A,#2Dh` at
  `0x9AB0`, base `0x2DC2`). It stays stock on purpose.
- Do not patch `0x2E53` (real code) to make room for the payload.
