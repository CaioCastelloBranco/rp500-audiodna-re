# GSP1101 C63 — decoding two unresolved data structures

**Date:** 2026-12-01
**Image:** `01_source_firmware/c63_fw.bin` (MD5 `cdb2abd429423794c2ea11e434db1ac6`,
1,048,704 bytes, `interleaved16` layout)
**Normalised image:** 16 × 64 KB bank bodies produced by
`04_analysis_scripts/bank_extract.py` (the 8-byte gap after each 64 KB body is
dropped). All offsets below are **bank-relative**; `flat = bank*0x10000 + offset`.
**Tools:** Python only. No Ghidra / no project lock.
**Re-derivation:** `04_analysis_scripts/agent_gspstruct_tables.py`.

```
python 04_analysis_scripts\bank_extract.py 01_source_firmware\c63_fw.bin --out %TEMP%\opencode\c63_flat.bin
python 04_analysis_scripts\agent_gspstruct_tables.py
```

---

## 0. Results in one paragraph

Neither structure is a table of offsets into a blob.

* **Bank 11, 0x9710–0x9760** is not a standalone table. It is **slot #7 of a
  30-record array** in bank 11 (headers at `0x844F + k*0x2AE`). Each slot is
  `[count 0x86 = 134][134 × (1-byte address, u32be value)]`, addresses running
  `0x5D..0xE2`, then a zero pad. The "increasing 32-bit sequence" is simply the
  **value column** of addresses `0x64..0x6F`; it is 12 values long and then
  turns negative at address `0x70`. The values behave like signed **Q8.24
  fixed point** (e.g. `0x18000000` → 24.0, `0x03333333` → 3.2,
  `0xE0000000` → −32.0), not like file offsets.
* **Bank 13, 0x7CE0–0x7E00** is the middle of a **100-entry u32be array at
  `0x7C9C..0x7E2B`**, terminated at `0x7E2C` by the word
  `0x7C9C0409 = (table_start << 16) | 0x0409`. All 100 values increase; the
  second difference is constant (76–79), i.e. the values form a quadratic ramp.
  The array is **byte-identical in C63, C48, v11, v12, v20, vC20 and RP500**,
  merely relocated: it is a build-invariant firmware constant, not per-preset
  data and not an offset table.

The two structures do not share a single non-zero 32-bit value and have
different encodings, counts, and repetition.

---

## 1. Bank 11, 0x9710–0x9760 — slot #7 of a record array

### 1.1 Exact record format

A record slot in bank 11 is 686 bytes (`0x2AE`):

| field | size | value (slot 0) | notes |
|---|---:|---|---|
| count | 1 | `0x86` (=134) | equals the record count |
| records | 134 × 5 = 670 | — | `[addr:1][value:u32be]` |
| pad | 15 | `00 …` | zero |
| **slot** | **686** | `0x2AE` | next slot at +0x2AE |

Record addresses run exactly `0x5D, 0x5E, … 0xE2` (134 entries, +1 each).
Slots start at `0x844F + k*0x2AE`, k = 0..29:

```
header 0x844F (bank 11)   count=0x86   records 0x8450..0x86ED   pad 0x86EE..0x86FC
...
header 0xD205 (bank 11)   count=0x86   records 0xD206..0xD4A3   pad 0xD4A4..0xD4AD (10 bytes)
```

The last slot's pad is truncated to 10 zero bytes because the next structure
(a 30-entry u16 table) begins at `0xD4AE`. All 30 slots pass the checks
`count == 0x86`, addresses `== 0x5D..0xE2`, and zero pad (script re-derives
this).

The **same 134-record layout** occurs 26 times in bank 4 (headers
`0x7943 + k*0x2AE`) as well: **56 instances** in total across banks 4 and 11,
each passing the `count == 0x86` / `addr == 0x5D..0xE2` check. So this is a
repeated record type in the firmware, not a one-off table.

### 1.2 The requested range

`0x9710–0x9760` lies inside **slot #7**:

| item | offset (bank 11) |
|---|---|
| count byte `0x86` | `0x9711` |
| first record (addr `0x5D`) | `0x9712` |
| requested start 0x9710 | 1 byte before the count — the last pad byte of slot #6 |
| last record (addr `0xE2`) | `0x99AB`; its value ends at `0x99AF` |
| pad | `0x99B0..0x99BE` |
| next slot header | `0x99BF` |

Example of the first bytes (`0x9711` onward):

```
9711  86                          count = 134
9712  5d 00 00 00 00              addr 0x5D, value 0x00000000
9717  5e 18 00 00 00              addr 0x5E, value 0x18000000
971c  5f 03 33 33 33              addr 0x5F, value 0x03333333
...
```

### 1.3 The "monotonically increasing sequence"

It is the **value column of addresses 0x64..0x6F**, 12 values. It ends because
address `0x70` is `0xFDBCE0FD` (negative as int32), not because the table ends.

| addr | value (hex) | value (dec) | delta |
|---|---|---:|---:|
| 0x64 | `0x0000053E` | 1,342 | — |
| 0x65 | `0x00000757` | 1,879 | 537 |
| 0x66 | `0x00000A7C` | 2,684 | 805 |
| 0x67 | `0x00000DA1` | 3,489 | 805 |
| 0x68 | `0x000013EC` | 5,100 | 1,611 |
| 0x69 | `0x00001D5C` | 7,516 | 2,416 |
| 0x6A | `0x0000303C` | 12,348 | 4,832 |
| 0x6B | `0x000055FB` | 22,011 | 9,663 |
| 0x6C | `0x0000B135` | 45,365 | 23,354 |
| 0x6D | `0x0001DB01` | 121,601 | 76,236 |
| 0x6E | `0x00097635` | 620,085 | 498,484 |
| 0x6F | `0x001E58E6` | 1,988,838 | 1,368,753 |
| 0x70 | `0xFDBCE0FD` | −37,953,283 (int32) | **break** |

Sum of the 11 deltas (the run's span) = **0x1E53A8 = 1,987,496**, which is
already ~1.9 × the whole 1 MB image.

### 1.4 Value semantics: signed Q8.24, not offsets

The recurring fractional bytes `0x33/0x66/0xCC` are 0.2/0.4/0.8 in a Q8.24
notation. Distinct values at the low addresses of the slots are exactly

| addr | raw | Q8.24 |
|---|---|---|
| 0x5D | `0x00000000` | 0.0 |
| 0x5E | `0x18000000` | 24.0 (others: 26.4, 28.0, 32.0, 40.0, 44.8 …) |
| 0x5F | `0x03333333` | 3.2 (others: 4.8, 7.2, 12.0, 20.8 … 44.8) |
| 0x60 | `0x1B333333` | 27.2 (others: 20.0 … 56.0) |
| 0x61 | `0xE0000000` | −32.0 (constant in all 30 slots) |
| 0x62 | `0xFB333334` | −4.8 (also −2.4, 0, 2.4, 4.8) |

This is a set of small decimal parameter values, not a set of addresses. In
slot #7, **48 of 134 values are negative as int32** and only 49 of 134 are in
`[0, 0x100000)`, so the value column cannot be a plain offset list.

The values differ between slots (132 of 134 addresses vary across the 30 bank-11
slots), and slot #7's 670-byte record body does not occur anywhere in C48, v11,
v20 or RP500. So these are **build-specific instance records** (parameter /
coefficient blocks) of a fixed format, not a firmware-wide constant.

Semantics beyond "Q8.24-like parameters loaded at consecutive addresses" are
**not established by the bytes** (see §5).

---

## 2. Bank 13, 0x7CE0–0x7E00 — a 100-entry u32 array with a self-pointer

### 2.1 Exact bounds

| item | value |
|---|---|
| first value | `0x7C9C` (`= 0x00000038`) |
| last value | `0x7E28` (`= 0x0005F1BE`); table ends after it at `0x7E2B` |
| entry count | **100** |
| bytes | 400 (`0x190`) |
| trailer word | `0x7E2C = 0x7C9C0409` |
| trailer meaning | high half `0x7C9C` = the table's own start; low half `0x0409` |

The requested slice `0x7CE0–0x7E00` is entries **17..89** of this array
(`0x7CE0` = entry 17 = `0x00003237`; `0x7E00` = entry 89). The array actually
starts 68 bytes earlier at `0x7C9C` and ends 43 bytes later at `0x7E2B`.

```
7C9C  00000038 000000BC 0000018D 000002AD 0000041A 000005D4 ...
7CE0  00003237 000037E2 00003DDB ...          (entry 17)
7E24  0005D385 0005F1BE                       (entries 98,99)
7E2C  7C9C0409                                (trailer)
```

### 2.2 Deltas and shape

All 100 values are strictly increasing.

| metric | value |
|---|---|
| first / last | 56 / 389,566 (`0x38` / `0x5F1BE`) |
| span | 389,510 (`0x5F186`) |
| delta range | 132 … 7,737 |
| first deltas | 132, 209, 288, 365, 442, 520, 598, 675, 753, 831, 908, 985 |
| last deltas | 7,426, 7,504, 7,582, 7,659, 7,737 |
| second differences | only **{76, 77, 78, 79}** |
| least-squares fit | `v(n) ≈ 38.7994·n² + 93.3040·n + 55.6823`, max residual 0.53 |

A constant second difference means the values are a **quadratic ramp**
(equivalently, the deltas are a near-linear ramp). This is the signature of a
computed/cumulative table (e.g. an x²-style or integrated-ramp table), not of
independently generated record offsets — though "cumulative sizes of records
whose size grows linearly" is the one other shape that would produce it (tested
and rejected in §3).

### 2.3 The trailer is a pointer, not a checksum

`0x7C9C0409` splits cleanly as `0x7C9C` (the table's own address) and
`0x0409`. The same word appears in every build with the **high half relocated
to that build's table address**:

| build | table address | trailer | low half |
|---|---|---|---|
| C63 (this image) | `0x7C9C` | `0x7C9C0409` | `0x0409` |
| C48 | `0x7BE8` | `0x7BE80406` | `0x0406` |
| v11 | `0x71C1` | `0x71C103F7` | `0x03F7` |
| v12 | `0x789E` | `0x789E03F2` | `0x03F2` |
| v20 | `0x799E` | `0x799E03F2` | `0x03F2` |
| vC20 | `0x7A24` | `0x7A2403F3` | `0x03F3` |
| RP500 v2.0 | `0x3C48` (bank 11) | `0x3C48040F` | `0x040F` |

The low half is **not a content checksum**: the 400 table bytes are identical in
all seven builds, yet the low half changes. It is build/address dependent. (CRC16
and simple sums of the table do not equal `0x0409` either.)

The same array appears at other places in bank 13 as the same structure type;
e.g. a 100-entry array at `0x7188` ends with `0x7188040A`, and one at `0x7510`
ends with `0x7510040A` (heuristic scan for words of the form
`(table_addr<<16)|code`).

### 2.4 The whole surrounding block is relocatable

Bytes immediately before the array are also build-invariant except for embedded
addresses. Two words 18 and 14 bytes before the table:

| word | C63 (`0x7C9C`) | C48 (`0x7BE8`) | change |
|---|---|---|---|
| table−18 | `0x796A0438` | `0x78B60435` | high −0xB4, low −0x03 |
| table−14 | `0x7AFA0436` | `0x7A460433` | high −0xB4, low −0x03 |

The table moved by exactly `0x7C9C − 0x7BE8 = 0xB4`, and both **high halves**
moved by the same `0xB4`: they are relocated internal addresses. (The low halves
also changed by −3 and are not explained; like the trailer's low half, they are
build/placement-dependent.) This is the fingerprint of a linker-relocated
constant blob: the 100 data values stay fixed, the address fields move with
placement.

---

## 3. Hypothesis tests

### H1 — "They are offsets into a blob; find the base and blob."

**Rejected for both, on byte evidence.**

*Bank 11 value column*
- Value at addr `0x70` is `0xFDBCE0FD`: negative as int32, and > the 1 MB image
  as unsigned. A valid offset cannot be either.
- The 12-value run's span is `0x1E53A8` (1,987,496) — larger than the entire
  1,048,576-byte image and ~30 × a 64 KB bank.
- The values are Q8.24-like decimals (§1.4), which is what parameters look like,
  not offsets.

*Bank 13 array*
- Span is **389,510 bytes** (`0x5F186`), i.e. 5.94 × 64 KB, so no base can keep
  the 100 entries inside bank 13.
- The last value `0x5F1BE` is > `0xFFFF`, so it is not a 16-bit address either
  (60 of 100 values exceed `0xFFFF`).
- Any base that keeps the 389 KB span inside the 1 MB image puts it across
  several banks. The simplest, base 0, maps the entries to `0x38..0x5F1BE` —
  **banks 0..5**, not bank 13. Concretely, base 0 + the first five values lands
  at bank 0 `0x0038`, `0x00BC` (inside an `LJMP`), `0x018D`, `0x02AD`, `0x041A`
  — all 8051 code/header, not record starts. The bank-11 run is the same: its
  first value `0x53E` lands in bank-0 code at `0x053E`. No 389 KB record blob
  exists in the image.
- If the values were offsets relative to a base, the *enclosing* blob would have
  to be the same in all seven builds (the table is byte-identical). No 389 KB
  region with those 100 boundaries exists in any of them.
- Conclusion: **not offsets into any blob contained in the firmware image.** A
  pointer into DSP-side memory cannot be excluded from the bytes alone, but
  nothing in the image supports it (see §5).

### H2 — "The deltas are record sizes; they sum to a region and land on the next boundary."

**Rejected for both.**

*Bank 13*: the deltas would be record sizes of 132 … 7,737 bytes, growing by
~77.5 bytes every record. Their sum is 389,510 = 5.94 × 64 KB; it is not a
multiple of 64 KB, not a multiple of the observed record sizes (`0x2AE` = 686,
`0x2C3` = 707), and the final value `0x5F1BE` does not land on any observed
boundary. The second difference being constant is far more simply explained by a
quadratic/generated ramp than by 100 independently sized records.

*Bank 11*: deltas are 537, 805, 805, 1,611, 2,416, 4,832, 9,663, 23,354, 76,236,
498,484, 1,368,753 — not a simple record-size progression; they sum to
1,987,496 > image size.

### H3 — "Do the two tables relate (e.g. presets vs something else)?"

**No supported relation.**

| | bank 11 slot #7 | bank 13 array |
|---|---|---|
| encoding | 5-byte `[addr][u32be]` records | plain u32be array |
| count | 134 | 100 |
| repetition | slot #7 of 30 in bank 11 (56 across banks 4/11) | one array (same type recurs in bank 13) |
| variation | differs between slots and between builds | byte-identical in C63/C48/v11/v12/v20/vC20/RP500 |
| termination | 15-byte zero pad (last slot 10) | self-pointer word `(start<<16)|code` |
| value shape | Q8.24-like, mixed signs | strictly increasing quadratic |

The sets share **zero** non-zero 32-bit values; the bank-13 array is not a
contiguous subsequence of the bank-11 record. They are different structure
types with different provenance.

### Positive control: what a real offset table in this firmware looks like

To show the negative result is not a parsing artifact, bank 11 contains an
actual 16-bit offset table at **`0xD4AE`**: 30 u16be values
`0x3170, 0x3433, 0x36F6, … 0x8187`, all deltas exactly **`0x2C3` = 707**, which
is the slot size of the adjacent 137-record family (`[count?][137×5]` slots at
`0x3176 + k*0x2C3`). It repeats. So the firmware *does* use true offset tables —
but they are 16-bit, constant-delta, and stay inside the bank. The two
structures in question have neither property.

---

## 4. What the bytes do and do not support

**Supported**

- Bank 11 record format and slot array (count/addresses/pad/period), and the
  fact that the "increasing sequence" is a 12-value local run that breaks at
  `0x70`.
- Bank 11 values are consistent with signed Q8.24 fixed point and are
  build/slot-specific.
- Bank 13 array bounds `0x7C9C..0x7E2B`, 100 entries, strictly increasing,
  second difference 76–79, trailer `(start<<16)|code` at `0x7E2C`.
- The bank-13 array is byte-identical across seven product images and is
  embedded in a relocated constant blob.
- Neither is an offset table into the 1 MB image; neither delta series is a set
  of in-image record sizes; the two do not relate.

**Not supported / unknown**

- The *semantic role* of the 134 bank-11 records (preset vs model vs coefficient
  block) is not proven. They look like parameter/coefficient blocks loaded at
  consecutive addresses, but "preset" is a guess.
- The bank-11 addresses `0x5D..0xE2` are not proven to be XRAM addresses; they
  are simply a consecutive address/tag field. A quick check against the existing
  parameter-name table (`05_evidence/2026-12-01_gsp_param_index.tsv`, 176
  named parameters, indices 0..175) does **not** map them one-to-one
  (0xE2 = 226 > 175), so they should not be read as parameter indices without
  more work.
- The low half of the bank-13 trailer (`0x0409`, `0x03F7`, …) is **unexplained**.
  It is not a checksum of the 400 bytes and it changes with build/placement.
- If the bank-13 values are offsets into DSP-side memory rather than into the
  flashed image, the firmware image cannot confirm or refute it. No base,
  pointer, or blob in the image matches the 389 KB span, so the offset reading
  is unsupported, not merely unproven.
- The quadratic bank-13 ramp is consistent with an x²/taper or
  cumulative-phase/chirp table, but the bytes do not select between those.

---

## 5. Reproduce

```
cd reverse-all
python 04_analysis_scripts\bank_extract.py 01_source_firmware\c63_fw.bin --out %TEMP%\opencode\c63_flat.bin
python 04_analysis_scripts\agent_gspstruct_tables.py
```

`agent_gspstruct_tables.py` prints the slot verification, the two value/delta
series, the quadratic fit, the H1/H2/H3 tests, the positive-control offset
table, and the seven-image cross-check. It reads the raw interleaved image
through `bank_extract.extract()`; no other input files are required for the
C63 result (the cross-image section only runs if the sibling images exist).
