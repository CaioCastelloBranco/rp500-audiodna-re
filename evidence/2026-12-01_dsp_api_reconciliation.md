# DSP-API agent report — parent verification and reconciliation

**Date:** 2026-12-01.
**Agent output:** `05_evidence/agent_dspapi_report.md`,
`agent_dspapi_decompiled_c.txt`, `agent_dspapi_fixed_ports.tsv`.
**Scope:** the 12 bank-15 DSP-facing entries (`B0B2`, `B466`, `B6A9`, `B8E8`,
`B9B2`, `BA95`, `BC52`, `BD16`, `BF75`, `9D44`, `D4CD`, `D6B4`).

The per-entry decompilation and port readings in the agent report are retained
as evidence. Two corrections it raised were re-checked against the bytes before
merging.

---

## Correction 1 — stale DPTR — **confirmed and applied**

The agent observed that `2026-12-01_bank15_dsp_access.tsv` attributed `MOVX`
sites to the last constant DPTR even after the pointer had been rebuilt from
registers, and named `9D44`'s `D05B` rows (plus `B0B2`'s `FE91`, `B466`'s
`F1A5/F1A6`) as artefacts.

Verified. At `9ED5` the code has already executed `MOV DPL,A` / `MOV DPH,A`
(`9ECE`, `9ED3`), so the address is computed, not `D05A`/`D05B`. The genuine DSP
access in `9D44` is the `MOV DPTR,#D05A ; MOVX A,@DPTR` poll at `9EA9`–`9EC2`.

Fix: `bank15_report.py` now clears the tracked DPTR on `MOV DPL,...` and
`MOV DPH,...`. Regenerating changed 19 rows. Material changes:

| Entry | Before | After | Cause |
|---|---|---|---|
| `9D44` | reads `D05A D05B`, writes `D05B` | reads `D05A` | computed pointer at `9ED5` |
| `B8E8` | wrote `E800` | no `E800` write; `E800` is a **read** at `B91D` | computed write at `B940` |
| `AB02` | read/wrote `D020` | — | `D020` belongs to the 14-byte `AB5E`, carved out |

`B8E8`'s `E800` access is real but is a read of bit 7, matching the agent's
"`E800` bit 7 → `TI`/`FIFLG1`". Consequently the bank-15 API has **7**
command-port **writers**, not 8: the eighth was the stale `E800` write.

The fix is conservative — writing only `DPL` discards a known `DPH` — but no
DSP classification changes as a result.

## Correction 2 — "thunks are not all `LJMP 0x0399`" — **observation right, conclusion wrong**

The agent correctly found that `04D9`, `0515`, `051B`, `0B7B`, `0F11` and
`0F17` use `LJMP 0x02DB` (bank 5) or `LJMP 0x0301` (bank 7), and that the
replicated block is therefore not uniformly `0x0399`. Re-checked:

```
04D9: 90 E4 2F   MOV DPTR,#E42F
04DE: 02 02 DB   LJMP 02DBh        ; bank 5

051B: 90 E9 78   MOV DPTR,#E978
0520: 02 03 01   LJMP 0301h        ; bank 7
```

But the conclusion — that "all 95 targets run in bank 15" must be scoped away —
does not follow. The 95 were enumerated *as the `LJMP 0x0399` subset*, and
`0x0399` ends in `LJMP 0278`, whose stub is `MOV P1,#FFh`, i.e. bank 15. The
correct statement is narrower than the agent's: the **whole thunk block** is not
`0x0399` (it is 508 thunks over 16 dispatchers), but the **95 bank-15 targets**
are exactly the `0x0399` subset and do run in bank 15.

This is recorded in `06_deliverable/rp500_far_call_api.md` §1–§3.

## Data refreshed as a consequence

- `2026-12-01_bank15_dsp_access.tsv` — regenerated with the fixed tracker.
- `2026-12-01_bank15_functions.tsv` — regenerated (454-entry pre-seed dump).
- `2026-12-01_rp500_inventory.tsv` — bank-15 block re-swept (497 entries) and
  spliced; total 14,903.
- `2026-12-01_rp500_logical_functions.tsv` — re-merged: 9,836 logical functions.
- `2026-12-01_far_call_api_targets.tsv` — reclassified from the refreshed
  inventory (95/95 present; 3 DSP, 7 command-port writers).
- `2026-12-01_far_call_surface.tsv` — new: every thunk by source bank.
