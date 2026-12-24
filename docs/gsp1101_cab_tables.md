# GSP1101 cabinet tables — extracted

**Status:** Phase 4/5 extraction. Static; nothing flashed.
**Image:** C63, corrected flat extraction. **Tool:** `gsp_cab_tables.py`.
**Data:** `05_evidence/2026-12-01_gsp_cab_tables.tsv` (98 rows).

---

## 1. Method

The cab menus are **pointer tables into string blocks**: each entry is a 16-bit
big-endian pointer to a NUL-terminated ASCII label. Three tables were found and
resolved:

| Table | Location | Entries | Content |
|---|---|---:|---|
| internal | bank 11 `0xEC25` | **44** | full internal name list, ending in `USER 1..10` |
| display subset | bank 5 `0x6FED` | 22 | factory display names only |
| display | bank 5 `0x7021` | **32** | `USER 1..10` + 22 factory display names |

## 2. The internal list (44 entries)

```
DIGI STONER, DIGI DARKMETAL, DIGI TRANSISTR, DIGI BROWN, DIGI MOSH,
DREAD ACOUSTIC, JMBO ACOUSTIC, DIRECT,
CHAMP1X8, DLUX1X12, DXRV1X12, BRIT1X12, GBSN1X12, BMAN2X12, TWIN2X12,
BRIT2X12, JAZZ2X12, BMAN4X10, CLAS4X12, GREN4X12, FANE4X12, BOTQ4X12,
VNTG4X12, RECT4X12, SOLO4X12, BRGT2X12, METL4X12, ROCK4X12, ALTR4X12,
DVTG4X12, CHNK4X12, SPNK4X12, DIGISPKR,
DIRECT, USER 1 … USER 10
```

Notes:

- The list is the **master name table**: it includes the acoustic models
  (`DREAD ACOUSTIC`, `JMBO ACOUSTIC`), the DigiTech-voiced models, `DIRECT`, the
  classic cab short names, `DIGISPKR` (the entry the earlier project renamed to
  `CAIO4X12`), a second `DIRECT`, and the ten user slots.
- This is why the earlier archive found `DIRECT`, `DREAD AC`, `JUMBO AC` in the
  RP500 manual list: the family shares the acoustic entries, not the whole list.

## 3. The display lists

`display_subset` (22) is the factory display names, in menu order:

```
CHAMP 1X8, DELUXE 1X12, DLXE RVB 1X12, BRITISH 1X12, GIBSON 1X12,
BLONDE 2X12, TWIN 2X12, BRITISH 2X12, JAZZ 2X12, BASSMAN 4X10,
BRITISH 4X12, GREENBACK 4X12, FANE 4X12, BOUTIQUE 4X12, VINTAGE 4X12,
RECTIFIED 4X12, DIGI SOLO 4X12, DIGI BRT 2X12, DIGI METAL 4X12,
DIGI ROCK 4X12, DIGI ALT 4X12, DIGI VNTG 4X12
```

`display` (32) = the ten `USER n` labels **prepended** to that same 22-entry
factory display list. That ordering — user slots first — matches the
`GLOBAL CABINET` menu strings found alongside it.

The 22 factory labels exist in **two** copies: short names at `0x6FED` and long
names at `0x7035` (e.g. `DELUXE 1X12` vs `DELUXE REVERB 1X12`). The 32-entry
`0x7021` list is the long variant with `USER 1..10` prepended. The menu opens
`0x6FED`/`0x7035`; it does not open `0x7021`, and no 32→44 mapping table was
found. See `05_evidence/2026-12-01_gsp_cab_trigger.md`.

## 4. What it tells us about the feature

- The user-cab feature added **ten labelled slots** to the menu tables; it did not
  replace factory entries.
- The internal table carries the **same ten slots**, so storage, UI and DSP
  selection share one index space.
- Two `DIRECT` entries exist in the internal list (one before the cabs, one
  before the user slots), which is worth remembering when mapping indices to
  DSP selections — the display list has no `DIRECT` at all.

## 5. Why this matters for the RP500 port

The RP500 will need exactly these three table shapes:

1. an internal name table extended with `USER 1..10`,
2. a display table with user slots (likely first, as on the GSP),
3. the same 10-slot index space shared by storage, UI and the DSP selector.

That is a table edit plus the stream/storage work — not a new concept. It also
confirms the wire protocol's ten slots from the code side.

## 6. Open

- Exact index mapping between the three tables (the duplicate `DIRECT` entries
  make the internal order ambiguous at that point).
- Which table the preset cab field and the global-cab variable index into.
- Where the user-slot *storage* index is applied (the `0x50000` layout is the
  wire/protocol side; the firmware offset still needs mapping).

## 7. Adjacent structures (found, not yet decoded)

Immediately before the internal `USER` table, bank 11 `0x9710`–`0x9760` holds a
structure that is **not** a pointer table:

```
9710: 00 86 5d 00 00 00 00 5e 18 00 00 00 5f 03 33 33
9720: 33 60 1b 33 33 33 61 e0 00 00 00 62 fb 33 33 34
9730: 63 ff ff fe f4 64 00 00 05 3e 65 00 00 07 57 66
9740: 00 00 0a 7c 67 00 00 0d a1 68 00 00 13 ec 69 00
9750: 00 1d 5c 6a 00 00 30 3c 6b 00 00 55 fb 6c 00 00
```

Two features are clear and one is not:

- **Clear:** a run of `(index, value)` entries with increasing indices
  (`0x5D`…`0x6C`) and small values (`00`, `18`, `03`, `1B`, `E0`, `FB`, `FF`,
  then zeros).
- **Clear:** a monotonically increasing sequence of 32-bit values
  (`0x53E`, `0x757`, `0xA7C`, `0xDA1`, `0x13EC`, `0x1D5C`, `0x303C`, `0x55FB`…),
  the shape of **variable-length record offsets**.
- **Not clear:** whether those offsets are into a preset blob, a cab parameter
  blob, or something else. No code reference to `0x9710`–`0x9750` is a direct
  `MOV DPTR,#imm`, so the structure is reached indirectly (likely through a
  menu-descriptor pointer).

If those records turn out to be per-cab parameter data, it would change the
cab-EQ answer — but the parameter model says otherwise (§4 of
`gsp1101_parameter_model.md`), so this is recorded as **unresolved**, not as a
counter-claim.

A similar ascending-offset table exists in bank 13 around `0x7CE0`–`0x7E00`.

## 7. Reproduce

```powershell
python 04_analysis_scripts\gsp_cab_tables.py --image "$env:TEMP\opencode\c63_flat.bin"
```
