# GSP1101 parameter model — extracted and indexed

**Status:** Phase 4 extraction. Static; nothing flashed.
**Image:** C63, corrected extraction.
**Tools:** `gsp_param_index.py` (authoritative), `gsp_params.py` (name pool).
**Data:** `2026-12-01_gsp_param_index.tsv` (176 rows), `2026-12-01_gsp_params.tsv`.

---

## 1. Structure

- **Name pool**: bank 8 `0xD800`–`0xEA47`, NUL-terminated names back to back.
- **Index table**: bank 8 **`0xE8EC`**, 2-byte big-endian pointers into the pool,
  one entry per parameter, ending when a pointer leaves the pool. It holds
  **176 entries** (`0`–`175`), all names unique.

So a parameter is addressed by **index**, and the index table is the map.

| Parameter | Index |
|---|---:|
| `CAB_TYPE` | **22** |
| `EQ_ONBY` | 23 |
| `EQ_BASS` / `EQ_MID` / `EQ_HIGH` | 24 / 25 / 26 |
| `EQ_BASS_FREQ` / `EQ_MID_FREQ` / `EQ_HIGH_FREQ` | 27 / 28 / 29 |
| `CAB_EN_XLR_LPF` | **173** |
| `WAH_CC_THRESH` / `WAH_CC_TOGGLE` | 174 / 175 |

## 2. Composition (176)

| Group | Count | Notes |
|---|---:|---|
| `ASSIGNLINK` | 48 | modulation matrix (8 links × 6 fields) |
| `DEL` | 15 | delay |
| `EFF` | 13 | assignable effect block |
| `STOMP` | 12 | stompbox slot |
| `EQ` | 10 | EQ block |
| `REV` | 10 | reverb |
| `WAH` / `COMP` / `GATE` | 8 / 7 / 7 | front end |
| `AMP` | 4 | on/type/gain/level |
| `AMPEQ` | 3 | amp tone stack |
| `CAB` | **2** | `CAB_TYPE`, `CAB_EN_XLR_LPF` |
| LFO1/2, VOLUME, links, MIDI/CC/footswitch/loop | rest | includes mixed-case names such as `FcCcSendFsw6`, `LoopMixIntL` |

## 3. The cab-EQ question, answered

- The only cab parameters are **`CAB_TYPE`** (index 22, model select) and
  **`CAB_EN_XLR_LPF`** (index 173, a routing/LPF switch).
- Tone shaping is a **separate** block: `EQ_*` at indices 23–29 (including the
  three frequencies) plus `AMPEQ_*`.
- Therefore there is **no per-cab EQ**. Cab voicing lives inside the DSP,
  selected by index; the host can only choose the model and then colour the
  whole chain with the EQ block.

The routes to a custom cab EQ are therefore: use the EQ block (chain-wide), or
replace the model with a user cab (the port, if the DSP accepts it).

## 4. Why this matters for the port

- The user-cab feature needs the `CAB_TYPE` index space extended with the ten
  user slots — the table work in `gsp1101_cab_tables.md`.
- There are **no hidden cab-EQ parameters to replicate**; the port adds a
  selectable model, not a parameter set.
- The index table is the key for mapping OpenGSP's `Hmg.Device.Params` IDs onto
  firmware indices — the next Phase 4 step.

## 5. Open

- The record bytes associated with each index (type, range, default) are not in
  this table; they sit elsewhere and are the remaining Phase 4 item.
- Whether the RP500 uses the same indices (a table diff would settle it).

## 6. Reproduce

```powershell
python 04_analysis_scripts\gsp_param_index.py --image "$env:TEMP\opencode\c63_flat.bin"
python 04_analysis_scripts\gsp_params.py      --image "$env:TEMP\opencode\c63_flat.bin"
```
