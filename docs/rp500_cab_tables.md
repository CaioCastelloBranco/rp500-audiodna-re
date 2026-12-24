# RP500 cabinet tables and cab IDs

**Status:** Phase 4 extraction. Static; nothing flashed.
**Image:** `rp500_v20.bin`. **Verified:** independently re-read here; see also
`05_evidence/agent_rp500_cab_tables.md` and `agent_rp500_cab_tables.py`.

---

## 1. Name table — bank 4 `0x478E`, 28 entries

28 × 2-byte big-endian pointers into the same bank, each to a NUL-terminated
8-character abbreviation:

| # | Name | # | Name | # | Name |
|---:|---|---:|---|---:|---|
| 0 | `CHAMP1X8` | 10 | `CLAS4X12` | 20 | `ALTR4X12` |
| 1 | `DLUX1X12` | 11 | `GREN4X12` | 21 | `DVTG4X12` |
| 2 | `DXRV1X12` | 12 | `FANE4X12` | 22 | `CHNK4X12` |
| 3 | `BRIT1X12` | 13 | `BOTQ4X12` | 23 | `SPNK4X12` |
| 4 | `GBSN1X12` | 14 | `VNTG4X12` | 24 | `DIGISPKR` |
| 5 | `BMAN2X12` | 15 | `RECT4X12` | 25 | `DIRECT` |
| 6 | `TWIN2X12` | 16 | `SOLO4X12` | 26 | `DREAD AC` |
| 7 | `BRIT2X12` | 17 | `BRGT2X12` | 27 | `JUMBO AC` |
| 8 | `JAZZ2X12` | 18 | `METL4X12` | | |
| 9 | `BMAN4X10` | 19 | `ROCK4X12` | | |

Cross-checked against the RP500 manual (28/28 tokens) and against a second
table: entries 0–24 form a contiguous 9-byte-stride label block at `0x3486`, and
25–27 reuse shared strings at `0x3465`/`0x3453`/`0x345C`.

## 2. Cab ID array — bank 7 `0x51A0`, 27 little-endian IDs

Aligned with names 0–26 (there is **no 28th value** — `JUMBO AC` has no ID):

```
571 572 573 623 624 577 576 613 626 579 614 616 584 583 622 625
609 611 618 619 620 621 612 608 585 570 607
```

| Name | ID | Name | ID | Name | ID |
|---|---:|---|---:|---|---:|
| CHAMP1X8 | 571 | BMAN4X10 | 579 | SOLO4X12 | 609 |
| DLUX1X12 | 572 | CLAS4X12 | 614 | BRGT2X12 | 611 |
| DXRV1X12 | 573 | GREN4X12 | 616 | METL4X12 | 618 |
| BRIT1X12 | 623 | FANE4X12 | 584 | ROCK4X12 | 619 |
| GBSN1X12 | 624 | BOTQ4X12 | 583 | ALTR4X12 | 620 |
| BMAN2X12 | 577 | VNTG4X12 | 622 | DVTG4X12 | 621 |
| TWIN2X12 | 576 | RECT4X12 | 625 | CHNK4X12 | 612 |
| BRIT2X12 | 613 | — | — | SPNK4X12 | 608 |
| JAZZ2X12 | 626 | — | — | DIGISPKR | 585 |
| | | | | DIRECT | 570 |
| | | | | DREAD AC | 607 |

The IDs fall into two clusters — **570–585** (16 entries) and **607–626**
(11 entries) — consistent with "classic" vs "DigiTech-voiced" model groups.

`JUMBO AC` having no ID is a concrete anomaly, not a decoding artefact: the
array is exactly 27 entries and the next bytes are not a 16-bit ID run.

## 3. Cross-version reproduction

The same 28-name sequence appears in:

- `rp500_v12.bin` bank 4 `0x4652` (big-endian, even offset)
- `rp500_v14.bin` bank 4 `0x43DD` (big-endian, **odd** offset)

So the table moves between builds, and an odd-offset table exists — worth
remembering when scanning other images. The **IDs are stable**: v12 (`0x53F0B`)
and v14 (`0x53EE1`) both carry the same 27 values as v20.

RP355 V14 has no `CHAMP1X8` label at all: it shares only the runtime with the
RP500, not the cabinet list. The GSP has the same 25 abbreviations plus its
extras (`gsp1101_cab_tables.md`).

**RP1000 V12 is not identical.** It has **26** model names (adds `JBL 2X15` at
index 9) and 27 IDs in `570–585` and `608–627`, including `627` for `JBL 2X15`;
`DREAD AC` has **no** ID there. The shape is the same, the list is
product-specific. See `05_evidence/2026-12-01_rp1000_cab_tables.md`.

**The cab id does not select a DSP descriptor.** `CAB_TYPE` is parameter index
**25** of the 104-entry RP500 name array at bank 6 `0xC563`; its value is sent as
an ordinary parameter. The DSP initialisation is fixed and start-up only
(`rp500_dsp_driver.md` §4.1), so adding user slots is a data-table + parameter
change plus a new stream, not a per-cab descriptor swap.

## 4. Relation to the GSP tables

The GSP's internal 44-name list (`gsp1101_cab_tables.md`) contains **the same 25
cab abbreviations** plus `DIRECT`, `DREAD ACOUSTIC`, `JMBO ACOUSTIC`, ten
`USER n` slots, and extra DigiTech models (`DIGI STONER`, `DIGI DARKMETAL`, …).

That makes the product split explicit:

| | RP500 | GSP |
|---|---:|---:|
| cabinet models | 25 | 25 + extras |
| `DIRECT` | yes | yes |
| acoustics | DREAD, JUMBO | DREAD, JUMBO |
| user slots | **0** | **10** |

The port is therefore not adding models — it is adding the **ten labelled user
slots** to a table that already exists in the same shape.

## 5. References to the tables (corrected)

An earlier version of this page listed eight byte-pair occurrences as "pointer
leads". Re-checking each in context shows they are **coincidental**: the pairs
sit inside 4-byte numeric tables, a jump table of `LJMP` entries, and a 32-bit
constant run. Only bank 4 `0x47CF` is structured (nine bytes after the name
table, inside a bytecode/parameter stream), and even that is a literal operand
rather than a pointer-table entry.

A search of all 16 banks finds **no** `MOV DPTR,#478Eh` and **no**
`MOV DPTR,#51A0h`. The tables are therefore reached by a computed base in a
data-driven interpreter, not by a direct pointer. The leads are withdrawn; see
`05_evidence/2026-12-01_cab_table_references.md` for the per-site verdicts.

Adjacent (unverified) lead: bank 6 `0x9D46` holds five 5-byte records
`{tag, u32}` with Q8.24-like values (0.2, 0.4, 0.6, 0.8, 1.0), structurally the
same family as the GSP bank-11 slots. Its consumer is unknown.

## 6. Open

- Which ID is sent to the DSP, and through which parameter (`CAB_TYPE` index in
  the RP500's own parameter model is still unmapped).
- Why `JUMBO AC` lacks an ID.
- The table-of-tables structure above.

## 7. Reproduce

```powershell
python 04_analysis_scripts\agent_rp500_cab_tables.py
```
