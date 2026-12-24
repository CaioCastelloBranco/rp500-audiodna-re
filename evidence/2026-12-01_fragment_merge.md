# Fragment merge — 14,950 blocks to 9,949 logical functions

**Date:** 2026-12-01
**Tool:** `04_analysis_scripts/merge_fragments.py`
**Data:** `05_evidence/2026-12-01_logical_functions.tsv`
**Inputs:** the 16 per-bank audit logs from `bank_inventory.py` (Ghidra 12.2).

---

## 1. Method

The inventory seeds a function at every call and jump target, so one compiler
routine can appear as several entries. Where a block does **not** end in a
terminator (`RET`, `RETI`, `LJMP`, `SJMP`, `AJMP`, `JMP`), control falls through
to whatever starts at the next address. The script unions those edges
(union-find) and reports one row per logical function:

| Column | Meaning |
|---|---|
| `root` | the entry the chain resolves to |
| `members` | number of block entries merged into it |
| `size` | summed body bytes |
| `end` | last address of the final block |
| `member_entries` | every entry in the chain |

The Ghidra database is **not modified**; this is an analytical view over the
same data.

## 2. Result

| Metric | Value |
|---|---:|
| Block entries | 14,950 |
| Logical functions | **9,949** |
| Reduction | **33.5 %** |
| Fall-through edges | 5,001 |
| Merged groups (> 1 member) | 2,475 |
| Largest group | 19 blocks |
| Largest function | 2,137 bytes (bank 4 `0x6B3F`) |

Per bank:

| Bank | Blocks | Logical | | Bank | Blocks | Logical |
|---|---:|---:|---|---|---:|---:|
| 0 | 911 | 620 | | 8 | 1,098 | 640 |
| 1 | 778 | 534 | | 9 | 1,716 | 988 |
| 2 | 780 | 521 | | 10 | 1,289 | 753 |
| 3 | 375 | 309 | | 11 | 1,141 | 953 |
| 4 | 322 | 249 | | 12 | 2,090 | 1,116 |
| 5 | 628 | 472 | | 13 | 1,380 | 827 |
| 6 | 964 | 772 | | 14 | 395 | 321 |
| 7 | 608 | 489 | | 15 | 475 | 385 |

## 3. What it means

- The codebase is **~9.9k logical functions**, not ~15k. That is the number to
  use for naming work and for completion estimates.
- 5,001 chains prove the over-segmentation: those blocks are real control-flow
  continuations, not separate routines.
- The remaining ~5,000 unmerged blocks either terminate on their own or fall
  through into an address that is not a known entry (a branch into the middle of
  a block). The latter is a small residual gap.

## 4. Caveats

- Merging follows **fall-through only**. A block that ends with a jump into
  another block is not merged (it may be a tail call, which is a genuine edge).
- Chains are per bank; no cross-bank merging is attempted (bank calls go through
  the 0x0200 trampoline and are not direct control flow).
- A few merged roots do not terminate themselves (bank 4 `0xA3FE`, two members)
  because the chain ends in a block whose last instruction is not in the
  terminator set. They are flagged by the `last` column, not hidden.

## 5. Reproduce

```powershell
python 04_analysis_scripts\bank_inventory.py --banks 0-15 --out <inventory.tsv>
python 04_analysis_scripts\merge_fragments.py
```
