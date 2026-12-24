# RP500 vs GSP1101 parameter-name diff

**Date:** 2026-12-01.
**Inputs:** RP500 104-slot index at bank 6 `0xC563` (`2026-12-01_rp500_param_index.md`)
and the GSP1101 176-entry authoritative index
(`2026-12-01_gsp_param_index.tsv`, bank 8 `0xE8EC`).

---

## 1. Counts

| | RP500 | GSP1101 |
|---|---:|---:|
| indexed names | 104 slots (103 unique) | 176 (all unique) |
| shared exact names | **86** | **86** |
| only on RP500 | **17** | — |
| only on GSP | — | **90** |

The RP500 duplicate is slot 102/103 = `LFO2_WAVE`.

## 2. RP500-only (17): the expression/LFO block

```
LFO1_PARAM  LFO1_PARAM_L  LFO1_POS  LFO1_MIN  LFO1_MAX
LFO2_PARAM  LFO2_PARAM_L  LFO2_POS  LFO2_MIN  LFO2_MAX
TREDAL1_PARAM  TREDAL1_PARAM_L  TREDAL1_POS  TREDAL1_MIN  TREDAL1_MAX
VSW_TREDAL1_MIN  VSW_TREDAL1_MAX
```

`LFO1_SPEED`/`LFO1_WAVE`/`LFO2_SPEED`/`LFO2_WAVE` are shared; only the
min/max/position/param cells are RP500-only. The RP500 names its modulation
targets directly, where the GSP uses `ASSIGNLINK_*`.

## 3. GSP-only (90)

| Group | Count | Examples |
|---|---:|---|
| `ASSIGNLINK_*` | 48 | 8 links × `CTRL/MAX/MIN/PARAM_H/PARAM_L/POS` |
| routing / MIDI / loop | 21 | `ExtCcSendLeft/Mid/Right`, `FcCcSendFsw6..9`, `LoopMix*`, `PARALLEL_Dry*`, `Seamless_*`, `SeriesParallel` |
| `DEL_*` | 5 | `DEL_DIVISION`, `DEL_DryLvl`, `DEL_PanLeft/Right`, `DEL_StereoMono` |
| `STOMP_*` | 4 | `STOMP_PARAM5..8` |
| `WAH_*` | 4 | `WAH_CC_THRESH`, `WAH_CC_TOGGLE`, `WAH_FC_MAX/MIN` |
| `REV_*` | 3 | `REV_DryLvl`, `REV_PanLeft/Right` |
| `EFF_*` | 3 | `EFF_DryLvl`, `EFF_PanLeft/Right` |
| `CAB_*` | 1 | `CAB_EN_XLR_LPF` (XLR output routing) |
| `COMP_*` | 1 | `COMP_PREPOST` |

## 4. What this means for the port

- The shared 86 include the whole core chain and **`CAB_TYPE`** — the only
  cabinet parameter on either product. There is no per-cab EQ on either side;
  the earlier conclusion holds.
- The RP500 is **not a subset**: it carries a 17-name LFO/expression block that
  the GSP expresses through `ASSIGNLINK_*`, and the GSP carries routing/MIDI/
  loop parameters the RP500 does not name.
- Parameter **numbers differ**: RP500 `CAB_TYPE` = 25, GSP `CAB_TYPE` = 22.
  Any port that reuses the GSP's parameter plumbing must translate indices.
- The GSP-only `CAB_EN_XLR_LPF` has no RP500 counterpart, consistent with the
  GSP's XLR outputs.

## 5. Limits

This is a **name-set** diff. It does not compare type, range, default or value
encoding; those remain separate work. `LFO2_WAVE` appears twice in the RP500
table (slots 102 and 103), so "103 unique" is a property of the bytes, not a
decoding error.

## 6. Reproduce

```python
import csv
d = open("01_source_firmware/rp500_v20.bin", "rb").read()
b6 = d[6*0x10000:7*0x10000]
rp = {b6[0xC563+18*k:0xC563+18*k+18].split(b"\x00")[0].decode().rstrip()
      for k in range(104)}
gsp = {r["name"] for r in csv.DictReader(
    open("05_evidence/2026-12-01_gsp_param_index.tsv"), delimiter="\t")}
print(len(rp & gsp), len(rp - gsp), len(gsp - rp))   # 86, 17, 90
```
