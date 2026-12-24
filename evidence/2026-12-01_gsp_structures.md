# GSP structural tables — what the bytes actually are

**Date:** 2026-12-01. **Image:** C63, corrected extraction.
**Source:** agent report `05_evidence/agent_gspstruct_report.md`; claims below
re-checked against the bytes, with one correction.

---

## 1. Bank 11 `0x9710` — slot #7 of a 30-slot array

Not a standalone offset table. It is **one slot of 30**, laid out as:

```
slot k at 0x844F + k * 0x2AE                       (k = 0..29)
  u8   count = 0x86 (134)
  134 x { u8 tag, u32be value }                    (tag 0x5D .. 0xE2)
  zero padding to the next slot
```

Verified: slot 0 `0x844F`, slot 1 `0x8711`, slot 29 `0x99BD` region; every slot's
count byte is `0x86`; slot 7 starts at `0x9711` and its records run to `0x99AF`,
with zero padding `0x99B0`–`0x99BE`.

The values look like **signed Q8.24 fixed point** (`0x18000000` → 24.0,
`0x03333333` → 3.2, `0xE0000000` → −32.0), and they differ per slot
(slot 0 `0x5E` value `0x28000000`, slot 7 `0x5E` value `0x18000000`).

## 2. Bank 13 `0x7C9C` — a 100-entry increasing u32 array

```
0x7C9C .. 0x7E2B   100 x u32be, strictly increasing
0x7E2C             trailer 0x7C9C0409  = (table_start << 16) | 0x0409
```

First value `0x38`, last `0x5F1BE`; the second difference is constant
{76, 77, 78, 79} (quadratic fit with < 0.6 residual). It is a build constant.

## 3. Hypothesis verdicts

| Hypothesis | Verdict | Reason |
|---|---|---|
| Offsets into a blob | **Rejected** (bank 11) | values can be negative or >1 MB; run span 1,987,496 |
| Offsets into a blob | **Rejected** (bank 13) | span 389,510 > 5.9 banks; last value `0x5F1BE`; base 0 lands inside 8051 code |
| Deltas = record sizes | **Rejected** | bank 11 deltas irregular; bank 13 deltas grow linearly and match no slot/bank size |
| The two tables relate | **Rejected** | no shared non-zero values, different encodings and counts |

**Positive control:** bank 11 `0xD4AE` is a genuine 16-bit offset table —
30 values `0x3170 + k·0x2C3` (constant delta = slot size 707). Neither target
structure has that shape, which is what makes the rejection credible.

## 4. Correction to the agent report

The agent stated the bank-13 array is byte-identical in **RP500** as well.
Verified false: RP500 bank 13 at `0x7C9C` is not the array, and the trailer
`7C 9C 04 09` does not occur in RP500 bank 13. The array is confirmed in C63;
its presence in C48/v11/v12/v20/vC20 is **agent-reported, not yet re-checked**
here.

## 5. What remains unknown

- The semantic role of the 134 records per bank-11 slot (preset? model?
  coefficients?). The `0x5D..0xE2` field is a consecutive tag, and it does **not**
  map onto the 176-name parameter table.
- The bank-13 trailer's low half (`0x0409`, varies per build, not a checksum).
- Whether either table is read by the DSP path at all (no DSP-port code
  references them so far).

## 6. Reproduce

```powershell
python 04_analysis_scripts\agent_gspstruct_tables.py
```
