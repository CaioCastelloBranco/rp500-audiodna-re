# RP500 cabinet name table (rp500_v20.bin)

**Status: FOUND.** One 28-entry cabinet name table, in bank 4 at
`0x478E` (file offset `0x4478E`). The names read from the bytes are
`CHAMP1X8` ... `JUMBO AC`, i.e. 24 amp/cab abbreviations + `DIGISPKR`,
`DIRECT`, `DREAD AC`, `JUMBO AC`.

Image: `01_source_firmware/rp500_v20.bin`, 1,048,576 bytes = 16 x 64 KiB banks.
No tracked file was modified and nothing was committed.

## Table location

| Item | Value |
|---|---|
| Bank | 4 |
| Bank-relative offset | `0x478E` |
| File offset | `0x4478E` (4 * 0x10000 + 0x478E) |
| Entry width | 2 bytes, 16-bit big-endian (high byte first) |
| Entries | 28 |
| Table span | `0x478E`-`0x47C5` (56 bytes) |
| Target | Strings in the same bank (bank 4) |
| Run terminator | u16 at `0x47C6` = `0x0479`, which is not an ASCII string start |

The first 25 labels (indices 0-24) are a contiguous block of 8-character +
NUL records at `0x3486`-`0x3566` (9-byte stride). The last three
(`DIRECT`, `DREAD AC`, `JUMBO AC`) are shorter shared strings at
`0x3465`, `0x3453`, `0x345C`; the same three strings are referenced by the
last three entries of the adjacent 53-entry amp-name table at `0x46B8`.

Pointer cells: entry *i* is at bank-relative `0x478E + 2*i`; add `0x40000`
for the file offset. Pointer high bytes are `0x34` for entries 0-13 and 25-27,
and `0x35` for entries 14-24 (targets `0x3504`-`0x355E`).

## Entry list (exactly as stored)

| # | pointer cell | target | name (raw) |
|---:|---|---|---|
| 0 | `0x478E` | `0x3486` | `CHAMP1X8` |
| 1 | `0x4790` | `0x348F` | `DLUX1X12` |
| 2 | `0x4792` | `0x3498` | `DXRV1X12` |
| 3 | `0x4794` | `0x34A1` | `BRIT1X12` |
| 4 | `0x4796` | `0x34AA` | `GBSN1X12` |
| 5 | `0x4798` | `0x34B3` | `BMAN2X12` |
| 6 | `0x479A` | `0x34BC` | `TWIN2X12` |
| 7 | `0x479C` | `0x34C5` | `BRIT2X12` |
| 8 | `0x479E` | `0x34CE` | `JAZZ2X12` |
| 9 | `0x47A0` | `0x34D7` | `BMAN4X10` |
| 10 | `0x47A2` | `0x34E0` | `CLAS4X12` |
| 11 | `0x47A4` | `0x34E9` | `GREN4X12` |
| 12 | `0x47A6` | `0x34F2` | `FANE4X12` |
| 13 | `0x47A8` | `0x34FB` | `BOTQ4X12` |
| 14 | `0x47AA` | `0x3504` | `VNTG4X12` |
| 15 | `0x47AC` | `0x350D` | `RECT4X12` |
| 16 | `0x47AE` | `0x3516` | `SOLO4X12` |
| 17 | `0x47B0` | `0x351F` | `BRGT2X12` |
| 18 | `0x47B2` | `0x3528` | `METL4X12` |
| 19 | `0x47B4` | `0x3531` | `ROCK4X12` |
| 20 | `0x47B6` | `0x353A` | `ALTR4X12` |
| 21 | `0x47B8` | `0x3543` | `DVTG4X12` |
| 22 | `0x47BA` | `0x354C` | `CHNK4X12` |
| 23 | `0x47BC` | `0x3555` | `SPNK4X12` |
| 24 | `0x47BE` | `0x355E` | `DIGISPKR` |
| 25 | `0x47C0` | `0x3465` | `DIRECT  ` (two trailing spaces) |
| 26 | `0x47C2` | `0x3453` | `DREAD AC` |
| 27 | `0x47C4` | `0x345C` | `JUMBO AC` |

Count = **28**. Names are reproduced verbatim; no name was supplied from a
list.

## How it was verified

1. **Mechanical scan (primary).** For every bank, at both byte alignments, a
   maximal run was taken of 2-byte 16-bit big-endian values that (a) point
   inside the same bank, (b) land on the start of a printable ASCII
   NUL-terminated string of 1-48 bytes, and (c) continue for at least 10
   entries. 13 candidate tables were found (see below). The run at bank 4
   `0x478E` is the only one whose 28 names all match the RP500 manual's
   cabinet abbreviations (score 28/28). It ends exactly when the next u16
   (`0x0479`) fails the string test, so 28 is the natural end, not a chosen
   cutoff.

2. **Manual cross-check.** `03_docs/RP500_OM_EN.txt`, "Cabinet" section
   (lines 1323-1369), prints the same identifiers in lowercase:
   `champ1x8`, `dlux1x12`, `dxrv1x12`, `brit1x12`, `gbsn1x12`, `bman2x12`,
   `twin2x12`, `brit2x12`, `jazz2x12`, `bman4x10`, `clas4x12`, `Gren4x12`,
   `fane4x12`, `botq4x12`, `vntg4x12`, `rect4x12`, `solo4x12`, `brgt2x12`,
   `metl4x12`, `rock4x12`, `altr4x12`, `dvtg4x12`, `chnk4x12`, `spnk4x12`,
   `digispkr`, `direct`. `DREAD AC` / `JUMBO AC` are named in the amp text
   (lines 1306-1307). All 28 firmware strings occur in the manual text
   (28/28). The manual order puts `digispkr`/`direct` before the two
   acoustic cabs; the firmware table puts `DIRECT`, `DREAD AC`, `JUMBO AC`
   at the end. Same set, slightly different order.

3. **Independent structural corroboration.** A separate 16-bit array at
   bank 7 `0x51A0` (27 little-endian u16 values in 560-660) reads
   `571, 572, 573, 623, 624, 577, 576, 613, 626, 579, 614, 616, 584, 583,
   622, 625, 609, 611, 618, 619, 620, 621, 612, 608, 585, 570, 607`.
   Position *i* of this array matches the documented cab ID for name index
   *i* (for example 571 = CHAMP1X8, 585 = DIGISPKR / "DigiTech Spkr
   Comp"/CAIO4X12, 570 = DIRECT, 607 = DREAD AC), which independently
   supports the name order. The array has no 28th value (no 606/JUMBO), so
   it is reported only as corroboration and is **not** used to add or correct
   a name.

4. **Cross-image stability.** The identical 28-name sequence (byte-for-byte
   same order) appears in:
   - `rp500_v12.bin`, bank 4 `0x4652`, big-endian u16 at an even offset;
   - `rp500_v14.bin`, bank 4 `0x43DD`, big-endian u16 at an **odd** offset.

   This shows the table is stable factory data, not a v2.0-only artifact
   (and shows the table is not required to be 2-byte aligned).

5. **Negative search for "marketing" cab names.** `TWEED`, `BLACKFACE`,
   `BRITISH`, `GREENBACK`, `CHAMP 1X8`, `DELUXE 1X12`, lowercase `4x12`
   do not exist as cabinet labels anywhere in the image. `TWEED` occurs
   only inside the amp label `DIGTWEED` (`0x3414`); `BRITISH1`/`BRITISH2`
   at `0x2DB9`/`0x2DC2` are amp labels. The RP500 firmware cabinet labels
   are the 8-character abbreviations only.

### Byte-order / alignment note

The 8051 has no alignment requirement, so a 16-bit table can start at an even
or odd offset; the scan therefore tried both parities. In both images the
pointer high byte changes partway through the cabinet table (v20: `0x34` ->
`0x35` at entry 14; v14: `0x32` -> `0x33` at entry 15), so reading the same
bytes at the opposite parity stops resolving the full table (it would break
exactly at that change). Only the correct parity (`0x478E` in v20, `0x43DD`
in v14, big-endian) resolves all 28 entries. The script reports the parity it
actually used.

## Candidate tables found by the scan (>= 10 entries)

`align` is the parity of the first pointer cell (0 = even, 1 = odd).

| bank | offset | n | align | contents |
|---|---:|---:|---:|---|
| 4 | `0x40F8` | 40 | 0 | effect names: `CHORUS`, `PHASER`, `FLANGER`, ... |
| 4 | `0x460E` | 18 | 0 | distortion/pedal names: `SCREAMER`, `808`, `SPARKDRV`, ... |
| 4 | `0x4668` | 11 | 0 | `On`/`OF` toggle labels |
| 4 | `0x46B8` | 53 | 0 | amp names: `57 CHAMP` ... `DIRECT  ` |
| **4** | **`0x478E`** | **28** | **0** | **cabinet names (this table)** |
| 4 | `0x4C16` | 17 | 0 | pitch/whammy names: `1 Oct Up`, `2nd Down`, ... |
| 4 | `0x6714` | 30 | 0 | numeric strings `66`, `72`, ... |
| 4 | `0x67FE` | 30 | 0 | MIDI-note strings `A=  G^`, ... |
| 14 | `0x2D96` | 22 | 0 | note names `A`, `B^`, `B`, ... |
| 4 | `0x408D` | 40 | 1 | overdrive/distortion names: `OVRDRIVE`, `DISTORTN`, ... |
| 4 | `0x49F3` | 35 | 1 | chorus/flanger names: `CECHORUS`, `TCCHORUS`, ... |
| 4 | `0x5E83` | 15 | 1 | octave names: `OCT DOWN`, `7TH DOWN`, ... |
| 4 | `0x5EE5` | 13 | 1 | key names: `KEY E`, `KEY F`, ... |

Only the `0x478E` run is cabinet-related. The four alignment-1 tables are
separate tables that happen to start at odd offsets, not alternate cabinet
tables.

## Caveat on the expected names

The task brief mentioned cabinet-like names such as `TWEED`, `BLACKFACE`,
`BRITISH`. Those words are **not** cabinet labels in `rp500_v20.bin`; they
appear only in amp labels/descriptions (and `TWEED` only inside `DIGTWEED`).
The actual 28 cabinet labels are the eight-character abbreviations listed
above. No names were guessed or inferred to bridge that gap.

## Reproduce

```
python 04_analysis_scripts/agent_rp500_cab_tables.py
python 04_analysis_scripts/agent_rp500_cab_tables.py --image 01_source_firmware/rp500_v12.bin
python 04_analysis_scripts/agent_rp500_cab_tables.py --image 01_source_firmware/rp500_v14.bin
```

The script prints every candidate table, selects the cabinet table by matching
against the manual tokens, prints all entries with their pointer targets, runs
the manual text cross-check, and dumps the related cab-ID array.

## Artifacts added

- `04_analysis_scripts/agent_rp500_cab_tables.py`
- `05_evidence/agent_rp500_cab_tables.md` (this file)

No existing tracked files were edited; no commit was made.