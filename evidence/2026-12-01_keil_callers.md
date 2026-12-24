# Product code above the C51 runtime — the caller map

**Date:** 2026-12-01
**Inputs:** `2026-12-01_rp500_inventory.tsv` (callers per function) and
`2026-12-01_keil_symbols.tsv` (runtime names).
**Script:** `04_analysis_scripts/keil_callers.py`
**Data:** `2026-12-01_keil_callers.tsv` (one row per edge).

---

## 1. Method

The inventory stores, for every function, the list of functions that call it
(Ghidra reference analysis). Inverting that gives the callee edges. Edges whose
caller is itself a named runtime routine are dropped, leaving **product →
runtime** calls — the first real view of the product layer.

## 2. Result

| Metric | Value |
|---|---:|
| Product → runtime edges | **981** |
| Distinct product callers | **529** |
| Named runtime routines receiving calls | 68 |

Top product functions by number of *distinct* runtime calls:

| Bank | Entry | Runtime calls | Implied character |
|---|---:|---:|---|
| 5 | `0x87ED` | 14 | heavy float + long + trig — window/coefficient maths |
| 7 | `0x85A9` | 14 | same profile |
| 5 | `0x7A34` | 11 | float + `_SQRT` — level/ratio computation |
| 5 | `0xB145` | 11 | float + long + trig |
| 14 | `0x6FF8` | 10 | float + `?C?SIDIV` — DSP parameter scaling |
| 15 | `0x5508` | 10 | pointer + long arithmetic — data movement |
| 15 | `0x7DA4` | 7 | pointer + copy — buffer handling |

Most-called runtime routines:

| Routine | Product callers |
|---|---:|
| `?C?FPADD` | 125 |
| `?C?LSTIDATA` | 97 |
| `?C?LSTXDATA` | 71 |
| `?C?FPMUL` | 54 |
| `?C?LLDCODE` | 45 |
| `?C?ICALL2` | 45 |

## 3. Caveats

- **`0x255F` is runtime, not product.** It appears in the table as a caller of
  six runtime routines because it is an un-symbolised C51 helper (the float
  range-reduction used by `_SIN`/`_COS`/`_TAN`, confirmed by decompiling it).
  at51 does not name it, so the filter cannot exclude it. Treat it as library.
- **Indirect calls are invisible.** 45 callers go through `?C?ICALL2`; their
  real targets are not resolved by this pass.
- `?C?LSTIDATA` / `?C?LSTXDATA` are data-movement primitives, so a high count
  means "does a lot of structured copies", not "does a lot of maths".

## 4. Why this matters

This is the shortcut out of `FUN_CODE_*`: the runtime layer is named, so a
function that pulls in fourteen of those routines can be described before a
single instruction is read. Bank 5 and bank 7 look like the arithmetic heart of
the product; banks 14/15 look like the DSP parameter path (consistent with the
driver living there).

## 5. First read of the heaviest caller (`b5:0x87ED`)

Decompiled with `DecompileAt.java`. It is a floating-point routine that:

- reads/writes float temporaries in XRAM `0xFCE7–0xFCFA` and `0xFCDB–0xFCDE`;
- multiplies by `0x3F800000` (= `1.0f`) and `0x39800000`;
- calls `_TAN` and `_COS`, then stores float results to XRAM `0xFB4E` and
  `0xFB5A`;
- divides by a phase/angle value and subtracts `1.0` before the `_COS` call.

That shape — tangent for a slope, cosine of a phase, 1.0 offsets, float output
buffers — is consistent with a **modulated filter / phase coefficient
generator** (phaser, flanger or a swept EQ), not with the cabinet model itself.
It is **not yet named**; the claim is structural, not semantic.

## 6. Next targets

1. Decompile `b5:0x87ED`, `b7:0x85A9`, `b5:0x7A34` — name what they compute
   (cab/EQ coefficient generation is the leading hypothesis).
2. Resolve the `?C?ICALL2` sites to recover indirect targets.
3. Cross-check `b14:0x6FF8` against the DSP register writes in bank 14/15: this
   is the most likely bridge between product parameters and the descriptor
   stream.

## 6. Reproduce

```powershell
python 04_analysis_scripts\keil_callers.py
```
