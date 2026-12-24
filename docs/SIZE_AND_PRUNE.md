# Size and what can be removed after the audit

**Measured 2026-12-01.** Working folder ≈ **900 MB**. The proof core is much
smaller; most of the bulk is regenerable or duplicated.

Nothing here has been deleted. This is the list to use **after** the audit.

---

## 1. What the checks actually read

`verify_all.py` and `audit_claims.py` are not size-blind. These paths are
**load-bearing** and must stay for `reproduce_all.py` to pass:

| Path | Used by |
|---|---|
| `01_source_firmware/` | every image check |
| `02_source_binaries/` | fixed-size checks for the vendor updaters/X-Edit |
| `03_docs/RP500_OM_EN.txt` | the manual cross-check |
| `05_evidence/updater_app.dll` | the `.NET` analysis check |
| `05_evidence/` (TSVs, notes, photos) | the evidence checks |
| `06_deliverable/`, `00_master/` | archive-hygiene checks |
| `07_open_source_tools/` | tool + `netupdaterclone_src` checks |
| `08_ghidra_banks/` | the tracked Ghidra inputs |
| `09_builds/updater_2.1/` | the patched-updater check |
| `09_builds/dspgate_1/`, `09_builds/recovery_stock_1mb/` | the port artifacts |
| `04_analysis_scripts/*.py`, `*.java` | every check imports/runs these |

Everything below is **not** read by the audit.

---

## 2. Safe to remove after the audit

| Path | MB | Why it is safe | Cost to restore |
|---|---:|---|---|
| `ghidra_proj122/` | 341.3 | not referenced; the 12.2 live database | re-run Ghidra analysis (hours) |
| `ghidra_proj/` | 81.4 | the Ghidra check accepts the tracked `08_ghidra_banks/` | re-run Ghidra analysis (hours) |
| `99_snapshot/project.bundle` | 122.9 | a duplicate of the git history; the version manifests are the useful part | `python 04_analysis_scripts/cut_snapshot.py` |
| `09_builds/updater_2.2/`, `updater_2.3_stock/` exes | 41.6 | only `updater_2.1` is checked | `patch_updater.py` |
| `04_analysis_scripts/**/zadig-2.9.exe`, `dfu-util*`, `lsusb*`, `libusb*` | ≈17 | USB utilities, not used by any check | re-download |
| `03_docs/*.pdf` except the RP500 manual text | ≈11.5 | only `RP500_OM_EN.txt` is read | vendor copies |

**Approximate saving: 615 MB → folder ~285 MB.**

If the `.git` repository is backed up elsewhere, the bundle is pure
duplication; if not, keep it until the next snapshot.

---

## 3. Do not remove (the audit depends on them)

- `02_source_binaries/` — specific file sizes are asserted.
- `05_evidence/updater_app.dll` — asserted by `verify_all`.
- `07_open_source_tools/` — tool presence and the 27 `.DigBin` resources.
- `09_builds/updater_2.1/` — asserted by both suites.
- `01_source_firmware/`, `03_docs/RP500_OM_EN.txt`, `08_ghidra_banks/`.
- `04_analysis_scripts/*.py` and the Ghidra Java scripts.
- `06_deliverable/`, `00_master/`.
- `09_builds/dspgate_1/`, `09_builds/recovery_stock_1mb/`.

Deleting any of these breaks `reproduce_all.py` until the check is changed.

---

## 4. A lean audit copy (~170 MB)

If the goal is a folder to hand to an auditor, copy only:

```
00_master/  01_source_firmware/  02_source_binaries/  03_docs/
04_analysis_scripts/  05_evidence/  06_deliverable/  07_open_source_tools/
08_ghidra_banks/  09_builds/dspgate_1/  09_builds/recovery_stock_1mb/
09_builds/updater_2.1/
```

Leave out `ghidra_proj*/`, `99_snapshot/`, `__pycache__/`, the
`04_analysis_scripts` USB utilities, and the non-RP500 PDFs. That is the set
the checks actually read.

---

## 5. After pruning

```powershell
python 04_analysis_scripts\reproduce_all.py
```

Expected: `C63 flat image`, `verify_all` (253), `audit_claims` (166),
`prove_claims` (12), `far_call_targets`, `gsp_block_pump`, `dspgate_patch` all
`PASS`.

If `ghidra_proj*` was removed, the Ghidra check passes via the tracked
`08_ghidra_banks/`; to resume Ghidra work, regenerate with
`bank_sweep.py` / `bank_inventory.py` (`00_master/AUDITOR_GUIDE.md` §3).
