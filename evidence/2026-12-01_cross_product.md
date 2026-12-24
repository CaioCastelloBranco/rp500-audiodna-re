# Cross-product sweep — Phase 3 start

**Date:** 2026-12-01
**Images:** RP500 v2.0, RP1000 v1.2, RP355 v1.4 (GSP C63 prepared, not swept).
**Pipeline:** Ghidra 12.2 + Keil8051, Keil symbol matching, fragment merge.
**Data:** `2026-12-01_rp1000_inventory.tsv`, `2026-12-01_rp355_inventory.tsv`,
`2026-12-01_keil_symbols_rp1000.tsv`, `2026-12-01_keil_symbols_rp355.tsv`,
`2026-12-01_rp1000_logical_functions.tsv`, `2026-12-01_rp355_logical_functions.tsv`.

---

## 1. Image layouts (and one correction)

Three layouts occur; `bank_extract.py` normalises all of them.

| Layout | Images | Rule |
|---|---|---|
| flat | RP500, GSP v11…vC20 | bank *k* at `k·0x10000` |
| bank0 + descriptors | RP1000, RP355 | bank 0 at 0; then 8-byte descriptors between banks (`k·0x10000 + (k−1)·8`) |
| interleaved16 | c48/c63 | **body *k* at `k·0x10008`** |

**Correction.** The archive previously extracted the interleaved GSP bodies at
`k·0x10008 + 8`. That is 8 bytes too far: the body starts with the Keil stub
`EA 80 68 02 30 7A 53 91` at `k·0x10008`, and the 8-byte descriptor follows the
body. Proof in `04_analysis_scripts/check_gsp_layout.py`:

```
body 0 at 0x000000: stub=True  ea 80 68 02 30 7a 53 91
+8 extraction would start bank 0 with: df 32 00 c0 86 75 86 00
C63 stream base-build pattern first at body offset 0x2F46
old convention (+8) would quote offset 0x2F3E
```

So GSP **instruction addresses** quoted in the earlier handoff are 8 bytes low
(e.g. `0x2F3E` is really `0x2F46`). Encoded CPU addresses — source bases,
XRAM cells — are unaffected, because they are code-space values, not file
positions.

Re-measured on the corrected C63 image:

| Check | Value |
|---|---|
| `0xD070` stores (`90 D0 70 F0`) | **34** — 2 per bank, 3 in banks 14/15 |
| `0xF5` terminator stores | **34** |
| stream base-build (`74 03 2E … 34 26`) | at body offset **`0x2F46`** (old: `0x2F3E`) |
| XRAM index cell `0x24FD` | present (50 refs) |
| XRAM length cell `0x2704` | present (69 refs) |

So the earlier structural claims are correct; only their quoted instruction
addresses move +8.

## 2. All four products are Keil C51

| Product | Runtime starts at | libfind hits | Named routines |
|---|---|---:|---:|
| RP500 v2.0 | `0x0F9E` | — | 1,118 |
| RP1000 v1.2 | `0x0F7C` | 1,500 | 1,005 |
| RP355 v1.4 | `0x100E` | — | 726 |
| GSP1101 C63 | `0x1238` | 1,199 | 1,145 |

`?C?FPSUB` at RP355 `0x100E` is byte-identical to RP500 `0x0F9E`, so the same
C51 runtime family is used; the offset differs only because the link layout
differs.

## 3. Inventories

| Product | Block entries | Logical functions | Clean | Named |
|---|---:|---:|---:|---:|
| RP500 v2.0 | 14,903 | **9,836** | 8,124 | 1,118 |
| RP1000 v1.2 | 14,966 | **10,053** | 8,118 | 1,005 |
| RP355 v1.4 | 11,621 | **7,736** | 6,344 | 726 |
| GSP1101 C63 | 15,855 | **10,804** | 8,848 | 1,145 |
| GSP1101 v11 (oldest) | 14,492 | **9,419** | 7,887 | 1,194 |

RP355 has 11 banks and ~22 % less code, consistent with a lower-tier product.

## 4. How much code is shared

### 4.0 GSP revisions: the transport predates the feature (re-verified)

Measured directly on the bytes, both images:

| | GSP v11 (oldest) | GSP C63 (IR build) |
|---|---:|---:|
| `0xD070` stores | **34** | **34** |
| `0xF5` terminators | **34** | **34** |
| shape | 2 per bank, 3 in banks 14/15 | same |
| index cell | `0x2164` | `0x24FD` |
| length cell | `0x1F5D` | `0x2704` |
| source base | `0x2063` + index | `0x2603` + index |

Same transport, moved cells. This confirms in the corrected coordinates what
the earlier archive concluded: **C54/C63 added the host-side feature, not the
DSP primitive.**

The body-hash comparison agrees from the other direction: C63 and v11 share only
**181 bodies (2.9 %)** — the runtime — so the revisions have **no code-level
continuity beyond the library**. The v11→C63 change is a full rebuild, and the
transport can only be compared structurally (same shape, moved cells), not by
alignment. This is why the earlier archive found "84 % of the image differs" and
no usable byte diff.

Instruction-body hashes (≥ 8 bytes, so tiny thunks do not dominate):

| Pair | Shared bodies | Share of A | Share of B |
|---|---:|---:|---:|
| RP500 ↔ RP1000 | **2,773** | 43.6 % | 45.1 % |
| RP500 ↔ RP355 | 132 | 2.1 % | 2.5 % |
| RP1000 ↔ RP355 | 156 | 2.5 % | 2.9 % |
| RP500 ↔ GSP C63 | 163 | 2.6 % | 2.6 % |
| RP1000 ↔ GSP C63 | 158 | 2.6 % | 2.6 % |
| GSP C63 ↔ GSP v11 | 181 | 2.9 % | 3.2 % |

The shared sets are dominated by named runtime routines (`?C?CCASE`,
`?C?PLDIDATA`, `?C?CSTPTR`, `?C?LLDXDATA`, …), which is expected.

**Interpretation.**

- **RP500 and RP1000 are the same platform generation.** Nearly half of each
  image is byte-identical, so Phase 3 can align them and treat the remainder as
  product-specific.
- **RP355 is a different codebase.** It shares only the C51 runtime (~2 %); its
  product code was not derived from the RP500/RP1000 tree. The byte-identical
  `?C?FPSUB` rules out a layout error as the explanation.
- **The GSP1101 is a different codebase too.** Despite the same Keil toolchain
  and the same AudioDNA2 part, C63 shares only ~2.6 % with RP500/RP1000 — again
  the runtime. The user-cab feature and the variable-length DSP transport live in
  GSP-specific code, not in a shared platform layer.
- This means the earlier handoff's "sibling platform" framing is true only at
  the *toolchain* level for RP355 and the GSP. Code alignment should be built on
  RP500↔RP1000; the GSP must be read on its own terms.

### 4.1 Where the sharing is — the platform map

95.7 % of the 2,773 shared bodies sit at **the same bank and address** in both
images, so the split is per bank, not scattered:

| Bank | RP500 functions | RP500 bytes | Shared bodies | Shared bytes | Share of bank |
|---|---:|---:|---:|---:|---:|
| 0 | 902 | 14,604 | 1 | 17 | 0.1 % |
| 1 | 768 | 12,887 | 0 | 0 | 0.0 % |
| 2 | 770 | 13,029 | 0 | 0 | 0.0 % |
| 3 | 376 | 6,276 | 44 | 396 | 6.3 % |
| 4 | 316 | 10,817 | 1 | 19 | 0.2 % |
| 5 | 621 | 27,844 | 0 | 0 | 0.0 % |
| 6 | 964 | 19,838 | 1 | 16 | 0.1 % |
| 7 | 601 | 32,016 | 3 | 57 | 0.2 % |
| **8** | 1,088 | 27,416 | 249 | 7,536 | **27.5 %** |
| **9** | 1,729 | 33,941 | 633 | 19,805 | **58.4 %** |
| **10** | 1,281 | 33,149 | 273 | 8,489 | **25.6 %** |
| **11** | 1,149 | 32,164 | 440 | 17,008 | **52.9 %** |
| **12** | 2,086 | 38,761 | 790 | 23,202 | **59.9 %** |
| **13** | 1,370 | 35,487 | 216 | 6,366 | **17.9 %** |
| 14 | 385 | 16,282 | 2 | 42 | 0.3 % |
| 15 | 496 | 39,226 | 0 | 0 | 0.0 % |
| **Total** | **14,903** | **393,737** | **2,653** | **82,953** | **21.1 %** |

**Banks 8–13 are the platform.** Banks 0–7 and 14–15 are product-specific
(UI, presets, and the DSP driver banks), which matches what Phase 2 found:
bank 14/15 carry the DSP driver, and banks 5/7 carry the heavy product maths.

The shared set skews small (44 % of bodies but 21 % of bytes), i.e. the shared
layer is utilities and the runtime, while the big product functions are not
shared.

`2026-12-01_platform_shared_bodies.tsv` lists every shared body with its
location in both images and its name (if any), largest first — the work list
for naming the platform layer once and inheriting it in both products.

Of the 2,773 shared bodies, **2,725 are still unnamed**; the largest unnamed
platform routines:

| Size | Location | |
|---:|---|---|
| 472 B | `b11:E8BA` | |
| 419 B | `b11:6888` | |
| 344 B | `b11:5A32` | |
| 329 B | `b11:644F` | |
| 302 B | `b11:CEBD` | |
| 272 B | `b12:F7B8` | |

Naming the platform layer is therefore high-leverage: one name covers RP500 and
RP1000 simultaneously, in banks 8–13 only.

## 5. Caveats

- Function boundaries differ slightly between images (seeding and analyzer
  versions), so a routine that is split differently will not hash-match even
  when the code is the same. The 44 % is therefore a lower bound for
  RP500↔RP1000.
- The RP1000/RP355 bank 0 begins with a product header (`32 …`) rather than the
  `EA` stub; the descriptor rule was verified against banks 1…15. Bank-0
  comparisons may be less complete.
- **Seed validity (found 2026-12-01).** Some seeds land **inside** an existing
  instruction; the seeder used to disassemble them anyway, producing overlapping
  instructions that make the decompiler fail (examples: bank 11 `0xEA5E/0xEA5F`,
  `0x6EF5/0x6EF7`). `SeedBank15.java` and `ApplySymbols.java` now refuse to
  start an instruction inside another. The inventories in this session were
  produced before the guard, so a small number of entries are affected; a
  regeneration will drop them.
- **GSP C63 was swept on the corrected extraction** (bodies at `k·0x10008`), so
  its addresses are 8 higher than any quoted against the old convention. Its
  inventory is `2026-12-01_c63_inventory.tsv`.

## 6. Next

1. Sweep GSP v11 (oldest build) to confirm the IR transport predates the
   feature in the corrected coordinates, and to see whether any GSP-to-GSP
   platform code exists across revisions.
2. Align RP500↔RP1000 by body hash and name the shared platform routines that
   are still `FUN_CODE_*` (banks 8–13; 2,735 unnamed bodies).
3. Diff RP500 vs RP1000 product-specific bodies; that difference is the
   product layer.
4. Re-check the earlier GSP claims (C3/C7) against corrected body offsets; their
   values stand, their quoted instruction addresses move +8.
