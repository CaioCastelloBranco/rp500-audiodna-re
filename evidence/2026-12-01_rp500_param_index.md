# RP500 parameter index table — 104 names at bank 6 `0xC563`

**Date:** 2026-12-01. **Image:** `rp500_v20.bin`.
**Result:** the RP500 parameter index is the slot number in a **104 × 18-byte**
name array at bank 6 `0xC563`. `CAB_TYPE` is index **25** (the GSP's is 22).

---

## 1. Layout

```
bank 6 0xC563 + 18*k    NUL-terminated name, padded to 18 bytes, k = 0..103
bank 6 0xCCB3           end of the name block (a symmetric pedal curve follows)
```

Verified: `0xC563 + 18*25 = 0xC725` = the `CAB_TYPE` string; every slot starts
with an uppercase token. Two slots have a trailing space before the NUL
(`AMPEQ_MID `, `EQ_MID_BANDWIDTH `), so compare after `rstrip`.

**Cross-version:** the same 104-slot array exists in v12 and v14, with
`CAB_TYPE` still at index 25:

| image | `WAH_ONBY` (0) | `CAB_TYPE` (25) |
|---|---|---|
| v12 | `0xC21D` | `0xC3DF` |
| v14 | `0xD13C` | `0xD2FE` |
| v20 | `0xC563` | `0xC725` |

**Caveat:** the array is embedded in a generated C-source preset template
(strings `// parameters per preset`, `PRG Name`, `Fast tbl group count`,
`Zmem count`, `Cmem count`, `Data count` at `0xC40A`–`0xC551`). Calling it the
live UI index space is an **inference**; what is proven is the 104-entry label
list and the `CAB_TYPE` ordinal.

## 2. The index

| # | Name | # | Name | # | Name |
|---:|---|---:|---|---:|---|
| 0 | WAH_ONBY | 35 | EQ_HIGH_BANDWIDTH | 70 | VOLUME_PRE |
| 1 | WAH_TYPE | 36 | GATE_ONBY | 71 | VOLUME_POST |
| 2 | WAH_VOLUME | 37 | GATE_TYPE | 72 | TREDAL1_PARAM |
| 3 | WAH_PEDAL | 38 | GATE_THRESHOLD | 73 | TREDAL1_PARAM_L |
| 4 | COMP_ONBY | 39 | GATE_ATTACK | 74 | TREDAL1_POS |
| 5 | COMP_TYPE | 40 | GATE_PARAM1 | 75 | TREDAL1_MIN |
| 6 | COMP_ATTACK | 41 | GATE_ATTEN | 76 | TREDAL1_MAX |
| 7 | COMP_TONE | 42 | GATE_PARAM2 | 77 | TONELIB |
| 8 | COMP_SUSTAIN | 43 | EFF_ONBY | 78 | FXLIB |
| 9 | COMP_LEVEL | 44 | EFF_TYPE | 79 | FXLIBLVL |
| 10 | STOMP_ONBY | 45 | EFF_PREPOST | 80 | EFFLINK1_MAX |
| 11 | STOMP_TYPE | 46 | EFF_LEVEL | 81 | EFFLINK2_MAX |
| 12 | STOMP_GAIN | 47 | EFF_PARAM1 | 82 | EFFLINK3_MAX |
| 13 | STOMP_LEVEL | 48 | EFF_PARAM2 | 83 | EFFLINK4_MAX |
| 14 | STOMP_PARAM1 | 49 | EFF_PARAM3 | 84 | MODIFIED |
| 15 | STOMP_PARAM2 | 50 | EFF_PARAM4 | 85 | VSWITCH_STATE |
| 16 | STOMP_PARAM3 | 51 | EFF_PARAM5 | 86 | PRESET_LEVEL |
| 17 | STOMP_PARAM4 | 52 | EFF_PARAM6 | 87 | VSW_TREDAL1_MIN |
| 18 | AMP_ONBY | 53 | DEL_ONBY | 88 | VSW_TREDAL1_MAX |
| 19 | AMP_TYPE | 54 | DEL_TYPE | 89 | LFO1_PARAM |
| 20 | AMP_GAIN | 55 | DEL_LEVEL | 90 | LFO1_PARAM_L |
| 21 | AMP_LEVEL | 56 | DEL_TIME_H | 91 | LFO1_POS |
| 22 | AMPEQ_BASS | 57 | DEL_TIME_L | 92 | LFO1_MIN |
| 23 | AMPEQ_MID | 58 | DEL_FEEDBACK | 93 | LFO1_MAX |
| 24 | AMPEQ_HIGH | 59 | DEL_DUCKER | 94 | LFO1_SPEED |
| **25** | **CAB_TYPE** | 60 | DEL_DUCKER_LVL | 95 | LFO1_WAVE |
| 26 | EQ_ONBY | 61 | DEL_BALANCE | 96 | LFO2_PARAM |
| 27 | EQ_BASS | 62 | DEL_SPREAD | 97 | LFO2_PARAM_L |
| 28 | EQ_MID | 63 | REV_ONBY | 98 | LFO2_POS |
| 29 | EQ_HIGH | 64 | REV_TYPE | 99 | LFO2_MIN |
| 30 | EQ_BASS_FREQ | 65 | REV_LEVEL | 100 | LFO2_MAX |
| 31 | EQ_MID_FREQ | 66 | REV_DECAY | 101 | LFO2_SPEED |
| 32 | EQ_HIGH_FREQ | 67 | REV_DAMPING | 102 | LFO2_WAVE |
| 33 | EQ_BASS_BANDWIDTH | 68 | REV_PREDELAY | 103 | LFO2_WAVE (duplicate) |
| 34 | EQ_MID_BANDWIDTH | 69 | REV_BALANCE | | |

The block order is the preset parameter order: WAH → COMP → STOMP → AMP +
AMPEQ → CAB → EQ → GATE → EFF → DEL → REV → volume → pedal → links → LFOs.

## 3. Product differences

- **RP500 `CAB_TYPE` = 25, GSP `CAB_TYPE` = 22.** The RP500 inserts the three
  `AMPEQ_*` parameters (22–24) before the cab; the GSP's parameter model has a
  separate `AMPEQ_*` block elsewhere. A port that reuses parameter indices must
  use the RP500 numbering.
- The RP500 index has `EFF_*` (43–52), `TREDAL1_*` (72–76), `LFO1_*`/`LFO2_*`
  (89–103) and `EFFLINK*_MAX`, which the GSP's 176-parameter model names
  differently or orders differently.
- Slots 102 and 103 both read `LFO2_WAVE`. This is what the bytes say; whether
  it is a vendor duplicate or a second waveform field is not established.

A precise name-set diff against the GSP's 176-entry index (86 shared, 17
RP500-only, 90 GSP-only) is in `2026-12-01_param_diff.md`.

## 4. What this does and does not give

**Gives:** the index half of the parameter model (index → name), and the exact
`CAB_TYPE` index. This is the table that the earlier 2-byte-pointer scan missed:
it is a **fixed-stride name array**, not a pointer table.

**Does not give:** type, range, default, and the runtime value encoding. Those
are separate arrays/handlers; the name block ends at `0xCCB3` and is followed by
a symmetric pedal curve, not by a type array.

## 5. Reproduce

```python
d = open("01_source_firmware/rp500_v20.bin", "rb").read()
b6 = d[6*0x10000:7*0x10000]
base, stride, n = 0xC563, 18, 104
names = [b6[base+stride*k:base+stride*k+stride].split(b"\x00")[0]
         .decode().rstrip() for k in range(n)]
assert names[25] == "CAB_TYPE"
assert b6[base+stride*25:base+stride*25+8] == b"CAB_TYPE"
```
