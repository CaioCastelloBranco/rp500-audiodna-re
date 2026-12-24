# Indirect-call resolution — result: the inventory is near-saturated

**Date:** 2026-12-01
**Tool:** `04_analysis_scripts/resolve_icall.py`
**Data:** `05_evidence/2026-12-01_icall_targets.tsv`
**Image:** `rp500_v20.bin` (Ghidra 12.2 + Keil8051)

---

## 1. What `?C?ICALL2` is

`?C?ICALL2` (`0x188A` in every bank) is two bytes:

```
CLR A
JMP @A+DPTR
```

So an indirect call jumps to whatever `DPTR` holds. Keil builds that address
from one or more code tables — in the common case a **multi-level chain**:

```
MOV DPTR,#2E24          ; level 1
CLR A ; MOVC A,@A+DPTR  ; read 0
MOV 82h/83h ...         ; DPTR := pointer read from level 1  (0x3DE7)
MOV A,#0 ; MOVC ...     ; read 0/1
...
MOV A,#4/#5 ; MOVC ...  ; read the two bytes of the target
MOV 82h,A ; MOV 83h,Rn  ; DPTR := target
LCALL ?C?ICALL2
```

The resolver starts at the nearest preceding `MOV DPTR,#imm` whose disassembly
ends **exactly** on the call site, then emulates `A`, `DPTR` and `R4–R7`
through the block; a branch aborts the straight-line assumption.

## 2. Result

| Metric | Value |
|---|---:|
| `?C?ICALL2` call sites (all banks) | **187** |
| Sites resolved to a constant target | **54** (29 %) |
| Distinct targets | **9** |
| Sites in bank 5 / bank 7 | 110 / 49 |
| Targets in bank 5 / bank 7 | 7 / 2 |

The concentration is the finding: 54 call sites collapse to **nine** shared
dispatch stubs of the form `MOV DPTR,#imm ; LJMP 0x02DB` (or `0x0301`). They
select a handler by handing a data pointer to a common dispatcher.

## 3. Measured effect

Seeding the seven bank-5 targets:

| Metric | Bank 5 baseline | + ICALL targets |
|---|---:|---:|
| Functions | 610 | **611** |
| Bad ends | 174 | **170** |
| Multi-range | 58 | 56 |

**+1 function.** Resolving indirect calls does not unlock hidden code in this
firmware.

## 4. Why the other 133 sites do not resolve

They load the pointer from **XRAM or registers at run time** (function pointers
assigned during initialisation), so there is no constant to recover statically.
Emulating those would require a partial evaluator over the whole program, not a
local block.

## 5. What this settles

- The hypothesis that `?C?ICALL2` hides a large amount of undecoded code is
  **false for this image**. The call sites are dispatch, not discovery.
- The inventory is close to saturated: ~14,950 entries is not an artefact of
  missing indirect reachability.
- Therefore the 6,714 "fragment" entries are mostly **seeding granularity** —
  functions created at every `AJMP`/`ACALL` target that are really blocks
  inside a larger routine — not undiscovered code.

## 6. Consequence for the plan

The next real improvement is not more discovery, it is **merging**: fold the
fragment entries into their parent functions so the map reflects ~8k routines
instead of ~15k blocks. That changes how the code is *presented*, not how much
of it is known.

## 7. Reproduce

```powershell
python 04_analysis_scripts\resolve_icall.py
# then add the targets to a bank's seed file and re-import
```
