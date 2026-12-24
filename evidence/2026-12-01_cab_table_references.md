# RP500 cab-table references — which "pointer sites" are real

**Date:** 2026-12-01. **Image:** `rp500_v20.bin`.
**Question:** the earlier cab-table note listed eight byte-pair occurrences of the
name table (`0x478E`) and the ID array (`0x51A0`) as "leads for the selection
path". Are they pointers?

**Answer: no.** All but one are coincidental byte pairs inside dense data. The
tables are not reached by a constant 16-bit pointer anywhere in the image.

---

## 1. Method

For each occurrence of the big-endian pair, the surrounding 0x40 bytes were
dumped and read as the structure they actually belong to. A real pointer must be
(a) aligned inside a pointer table or descriptor, and (b) lead to a plausible
data object. A pair that crosses a record boundary, or sits inside a 32-bit
numeric value, is noise.

## 2. Verdicts

| Occurrence | Context | Verdict |
|---|---|---|
| bank 4 `0x47CF` | 9 bytes after the 28-entry name table, inside a bytecode/parameter stream (`… FF 2F 53 0F 47 8E 00 00 0A 2E 2E …`) | **plausible literal**, not a table entry; consumer unknown |
| bank 10 `0xC20C` | 4-byte numeric records (`FF EE 98 7B`, `D6 00 7A 4D`, …); the pair crosses a boundary | coincidental |
| bank 11 `0x422A` | dense 4-byte table, duplicated at `0x5DBA`; pair embedded in values | coincidental |
| bank 11 `0x5DBA` | same table as `0x422A` | coincidental |
| bank 0 `0x7AB1` | inside a jump table of 3-byte `LJMP` entries (`02 04 10`, `02 0B 00`, `02 0C 00`, …) | coincidental |
| bank 6 `0x9C73` | dense numeric table | coincidental |
| bank 9 `0xA3C0` | dense 4-byte table | coincidental |
| bank 11 `0x4918` | 32-bit increasing constants (`51 A0 A0 63`, `52 7B 88 33`, …) | coincidental |

## 3. Instruction-level check

A search of all 16 banks for the literal loads

```
90 47 8E   MOV DPTR,#478Eh
90 51 A0   MOV DPTR,#51A0h
```

finds **zero** occurrences. The tables are therefore referenced indirectly — by
a descriptor/bytecode interpreter whose base is computed at run time — not by a
direct 16-bit pointer. The earlier "leads" section conflated a raw byte scan
with pointer discovery and is withdrawn.

## 4. Adjacent observation (unverified)

Bank 6 `0x9D46` starts a run of five 5-byte records

```
d1 19999999   d2 33333333   d3 4CCCCCCC   d4 66666666   d5 7FFFFFFF
```

i.e. tag + a signed Q8.24-like value (0.2, 0.4, 0.6, 0.8, 1.0). This is
structurally the same family as the GSP bank-11 slots (`tag + u32 Q8.24`), and
would be a plausible coefficient/default block. Its consumer and record
boundary after `d5` are **not** established; it is recorded as a lead, not a
claim.

## 5. Reproduce

```python
d = open("01_source_firmware/rp500_v20.bin", "rb").read()
for k in range(16):
    b = d[k*0x10000:(k+1)*0x10000]
    assert b.find(bytes.fromhex("90 47 8e")) < 0
    assert b.find(bytes.fromhex("90 51 a0")) < 0
```
