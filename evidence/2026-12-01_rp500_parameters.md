# RP500 parameter vocabulary vs the GSP

**Date:** 2026-12-01. **Image:** `rp500_v20.bin`. **Status:** extraction, partly open.

## 1. The vocabulary is shared

Scanning the RP500 image for uppercase parameter tokens finds the same families
as the GSP, in **bank 6**:

| Family | RP500 names |
|---|---|
| `CAB_` | `CAB_TYPE` only |
| `EQ_` | `EQ_BASS`, `EQ_BASS_FREQ`, `EQ_BASS_BANDWIDTH`, `EQ_MID*`, `EQ_HIGH*`, plus `EQ_ONBY` |
| `AMP_` | `AMP_ONBY`, `AMP_TYPE`, `AMP_GAIN`, `AMP_LEVEL` |
| `AMPEQ_` | `AMP_EQ_BASS`, `AMP_EQ_MID`, `AMP_EQ_HIGH` |
| `COMP_` | on/type/attack/tone/sustain/level |
| `STOMP_` | on/type/gain/level/param1–4 |
| `GATE_` | on/type/threshold/attack/atten/param1–2 |
| `DEL_` | on/type/level/time/feedback/ducker/balance/spread |
| `REV_` | on/type/level/predelay/decay/damping/balance |
| `WAH_` | on/type/volume/pedal |

The RP500 name pool is packed strings starting at **bank 6 `0xC6A7`**
(`AMP_ONBY`), with no fixed stride.

## 2. Product differences that the vocabulary shows

- **RP500 `EQ_*` has `*_BANDWIDTH` parameters**; the GSP's `EQ_*` block does not
  expose bandwidth names.
- **RP500 has no `CAB_EN_XLR_LPF`** — that is GSP-only, matching its XLR outputs.
- The GSP carries an `EFF_*` block and 48 `ASSIGNLINK_*` names; no `ASSIGN`
  tokens were found in the RP500 image, so its modulation model is named
  differently or absent.
- Both have exactly one cab-selection parameter: `CAB_TYPE`.

**Consequence for "can I change cab EQ":** on the RP500 too, the cab is selected
by `CAB_TYPE` and tone lives in `EQ_*`/`AMPEQ_*`. There is no per-cab EQ
parameter on either product.

## 3. Open

- The RP500's own index table (index → name) was **not** found as a 2-byte
  pointer table. Bank 11 `0x35E8` holds 4-byte values pointing into bank 0/1/3
  code and data (e.g. `0x00008527`, `0x00009240`, `0x010827`), which are
  handler/data addresses, not name pointers.
- The RP500 parameter *record* layout (type/range/default) remains unmapped.

## 4. Reproduce

```python
d = open("01_source_firmware/rp500_v20.bin", "rb").read()
b6 = d[6*0x10000:7*0x10000]
i = b6.find(b"CAB_TYPE\x00")          # 0xC725
```
