# RP500 v2.0 — how a cabinet's DSP descriptor is selected

**Date:** 2026-12-01
**Image:** `01_source_firmware/rp500_v20.bin`
**SHA-256:** `718fda7de9206838d5e4945d7cff0c890c3573dc68c81142df23f7dab765fa11`
**Bank-15 slice:** `08_ghidra_banks/rp500_v20_bank15.bin`
(`a4ec35124f214463ef330241a6a1be3d92bf3b639db8cefcfdb66a0854d0c9d3`)
**Method:** static only. In-house `d51.py` disassembler + byte scans. No hardware,
nothing flashed, nothing committed. Two new files only:
`04_analysis_scripts/agent_desc_disasm.py`,
`04_analysis_scripts/agent_desc_evidence.py`.

---

## 1. Answer

**There is no cabinet selection of a DSP descriptor.** The RP500 sends one
fixed pair of DSP blobs, once, from the power-up initialisation code:

| blob | source | destination | length | selected by |
|---|---|---|---|---|
| DSP register image | bank 15 `0x2CBB` | `0xD000 + i` | 113 B (index `0x59` skipped) | nothing — immediate in the instruction |
| descriptor byte stream | bank 15 `0x2E3B` | DSP data port `0xD070` | 24 B (stop decided by the DSP handshake) | nothing — immediate in the instruction |

The one 16-bit value the code does look up in a table (`0x2E2C[index]`) is
`0xD000`, the base address of the DSP window, and **`index` is hard-bound to 1**
(`0xB7D5` `SUBB A,#01h` / `0xB7D8` `SUBB A,#00h`), so only element 0 is ever
read.

So this is case **(a) of the question: a fixed descriptor stream, with
`CAB_TYPE` only as a parameter.** The conclusion is structural, not a guess:
the 24-byte descriptor and the 113-byte register image each occur **exactly
twice** in the whole 1 MiB image (the bank-14 and bank-15 copies of the same
driver), and **no code other than the builder ever writes the base field of the
5-byte record that carries the descriptor address** — the 30 computed accesses
to `0xFE4D+5i` in bank 15 are all reads.

`CAB_TYPE` is parameter index **25** of the 104-entry bank-6 parameter-name
array at `0xC563`; its value is a cab id in `570…626` (`0x23A…0x272`), which
cannot index `0x2E2C` (1 element), `0x2CBB` (`0…0x70`) or any other table in
the image. It is a value sent to the DSP later as an ordinary parameter; it is
not a pointer or a table index in this code.

---

## 2. Where the code runs — the six call sites

Absolute-reference sweep (`agent_desc_evidence.py` §2), all 16 banks:

```
0xB7C3  LCALL 0x8A9D  0x8B04  0xCBF0     (3 sites, bank 15 only)
0xBDE7  LCALL 0x8AB3  0xCC03  0xCC13     (3 sites, bank 15 only)
0xB7CD  LJMP  0xB85D  0xB861            (internal loop only)
0xB864  LJMP  0xB7DC                    (internal only)
0xB7DF, 0xB86A, 0xB8A2, 0xBE97          (no absolute reference at all)
```

`0xB7DF`, `0xB86A` and `0xBE97` have no absolute branch into them, so the only
way to reach the record build is through the `0xB7C3` prologue, and the only
way to reach the pump is through `0xBE00`/`0xBE24`.

The two host routines are:

| routine | reached from | role |
|---|---|---|
| `0x89D2` (525 B) | `0xCC09` only | "bring the DSP up": `B7C3` at `0x8A9D`, `BDE7` at `0x8AB3`, then a second `B7C3` at `0x8B04` on the branch taken when bit 1 of the status byte at `frame+3` is set (`0x8AFE JB E1h,8B04`; the other branch is `LJMP 0x8BD8`) |
| `0xCBC4` (117 B) | `0xD6E3` only | direct `0xB8=0`, direct `0xA8=0`, direct `0x87=0x80`, `LCALL C0E6`, `LCALL CD8B`, `0xFCAD=0`, `0xFB3A=0`, `LCALL DFDE`, `LCALL CDF5`, `LCALL 0x001A`, store `R6:R7` to `0xFDFA/0xFDFB`, then `B7C3` at `0xCBF0`, `BDE7` at `0xCC03`, `89D2` at `0xCC09`, `BDE7` again at `0xCC13` |

The immediately preceding code in the same routine (`0xD6C0`–`0xD6DA`) is the
part that clears `0xE200/0xE400/0xEE00/0xE600`, sets the command latch
`0xFDFC = 0xC4` and writes `0xE000 = 0xC4`.

`0xD6E3` is followed by `LCALL 0xC953` and then an unconditional
`SJMP 0xD6F1` self-loop at the end of the routine, i.e. the sequence is part of
start-up and does not return to a preset dispatcher. *(inferred from the
sequence; the routine containing `0xD6E3` has no function record in
`2026-12-01_bank15_functions.tsv`, so its caller was not established.)*

**Consequence:** the descriptor is written to the DSP during start-up. Changing
the cabinet cannot re-send it, because there is no third entry point and no
other writer of the record base.

---

## 3. Annotated disassembly

Full listing: `python 04_analysis_scripts/agent_desc_disasm.py`.
Two decoding notes that matter here:

* `25 E0` is `ADD A,ACC` (`A = A*2`), **not** `ADD A,#E0h`. `d51.py` prints the
  direct-address form. At `0xB7E0` this is the shift that turns a record index
  into a byte offset of a 16-bit word table — reading it as an immediate gives
  a nonsense table base (`0x2F0C`) and is the single most likely way to
  mis-analyse this function.
* direct `0xE0/0xF0/0x82/0x83/0xAF/0x38` are `ACC/B/DPL/DPH/EA/IROM frame
  pointer`.

### 3.1 `0xB7C3` — build one 5-byte record

```
B7C3: 15 38      DEC 38h          IRAM 0x38 = C51 local-frame pointer; allocate 2 bytes
B7C5: 15 38      DEC 38h
B7C7: a8 38      MOV R0,38h
B7C9: e4         CLR  A
B7CA: f6         MOV  @R0,A       local[0] = 0
B7CB: 08         INC  R0
B7CC: f6         MOV  @R0,A       local[1] = 0      => 16-bit index = 0
B7CD: a8 38      MOV  R0,38h      <-- loop head
B7CF: e6         MOV  A,@R0
B7D0: fc         MOV  R4,A        R4 = index HIGH
B7D1: 08         INC  R0
B7D2: e6         MOV  A,@R0
B7D3: fd         MOV  R5,A        R5 = index LOW
B7D4: c3         CLR  C           compare index with 1
B7D5: 94 01      SUBB A,#01h
B7D7: ec         MOV  A,R4
B7D8: 94 00      SUBB A,#00h
B7DA: 40 03      JC   B7DF        index < 1 -> build the record
B7DC: 02 B8 64   LJMP B864        index >= 1 -> go straight to the copy
B7DF: ed         MOV  A,R5
B7E0: 25 e0      ADD  A,ACC       A = 2*index.lo   (byte offset in a word table)
B7E2: ff         MOV  R7,A
B7E3: ec         MOV  A,R4
B7E4: 33         RLC  A           R6:A = 2*index (16-bit)
B7E5: fe         MOV  R6,A
B7E6: 74 2c      MOV  A,#2Ch
B7E8: 2f         ADD  A,R7
B7E9: f5 82      MOV  DPL,A
B7EB: 74 2e      MOV  A,#2Eh
B7ED: 3e         ADDC A,R6
B7EE: f5 83      MOV  DPH,A       DPTR = 0x2E2C + 2*index
B7F0: e4         CLR  A
B7F1: 93         MOVC A,@A+DPTR   R6 = table[index] high byte
B7F2: fe         MOV  R6,A
B7F3: 74 01      MOV  A,#01h
B7F5: 93         MOVC A,@A+DPTR   R7 = table[index] low byte
B7F6: ff         MOV  R7,A       R6:R7 = big-endian word at 0x2E2C+2*index
B7F7: 90 fe 4d   MOV  DPTR,#FE4D  base of the 5-byte record array
B7FA: 75 f0 05   MOV  B,#05h      record stride = 5
B7FD: ed         MOV  A,R5
B7FE: 12 17 cd   LCALL 17CD      DPTR += index.lo * 5
B801: ec         MOV  A,R4
B802: 75 f0 05   MOV  B,#05h
B805: a4         MUL  AB          A = low(index.hi * 5)
B806: 25 83      ADD  A,DPH
B808: f5 83      MOV  DPH,A      DPTR = 0xFE4D + 5*index  (exact, mod 0x10000)
B80A: ee         MOV  A,R6
B80B: f0         MOVX @DPTR,A     record[+0] = base HIGH
B80C: a3         INC  DPTR
B80D: ef         MOV  A,R7
B80E: f0         MOVX @DPTR,A     record[+1] = base LOW
...
B816: 90 fe 50   MOV  DPTR,#FE50  record+3
B829: f0         MOVX @DPTR,A     record[+3] = 0x00
B82A: 90 fe 4f   MOV  DPTR,#FE4F  record+2
B83D: 74 ff      MOV  A,#FFh
B83F: f0         MOVX @DPTR,A     record[+2] = 0xFF
B840: 90 fe 51   MOV  DPTR,#FE51  record+4
B853: e4         CLR  A
B854: f0         MOVX @DPTR,A     record[+4] = 0x00
B855: a8 38      MOV  R0,38h      index++
B857: 08         INC  R0
B858: 06         INC  @R0
B859: e6         MOV  A,@R0
B85A: 18         DEC  R0
B85B: 60 03      JZ   B860        low wrapped? -> carry into high
B85D: 02 B7 CD   LJMP B7CD        loop (the bound check now exits to 0xB864)
B860: 06         INC  @R0
B861: 02 B7 CD   LJMP B7CD
```

**Data flow.** The only input to the whole record build is the IRAM 16-bit
local at `[0x38]/[0x39]`, which the prologue zeroes at `0xB7C9`–`0xB7CC` and
which the bound check at `0xB7D5` compares against **1**. Therefore the record
is built exactly once, with `index = 0`, and the word it reads is
`0x2E2C[0] = 0xD000` (bytes `d0 00`).

**No XRAM is read before the write** — the cab index cannot reach this code.

Recursion/nesting note: the four `LCALL 17CD` sites recompute the record
address for each of the five fields from scratch (`0xFE4D`, `0xFE4F`, `0xFE50`,
`0xFE51` + `5*index`), which is why the same `*5` arithmetic appears four
times; the offsets 0,2,3,4 within the 5-byte stride are exact.

### 3.2 `0xB864` — copy the 113-byte DSP register image

```
B864: a8 38      MOV  R0,38h      reset the index to 0
B866: e4         CLR  A
B867: f6         MOV  @R0,A
B868: 08         INC  R0
B869: f6         MOV  @R0,A
B86A: a8 38      MOV  R0,38h      <-- loop head
B86C: e6         MOV  A,@R0
B86D: fe         MOV  R6,A        R6 = index HIGH
B86E: 08         INC  R0
B86F: e6         MOV  A,@R0
B870: ff         MOV  R7,A        R7 = index LOW
B871: c3         CLR  C
B872: 94 71      SUBB A,#71h      index - 0x71 (113)
B874: ee         MOV  A,R6
B875: 94 00      SUBB A,#00h
B877: 50 29      JNC  B8A2        index >= 0x71 -> finished
B879: ef         MOV  A,R7
B87A: 64 59      XRL  A,#59h
B87C: 4e         ORL  A,R6
B87D: 60 18      JZ   B897        index == 0x59 -> skip this register
B87F: a8 38      MOV  R0,38h      reload index
B881: e6         MOV  A,@R0
B882: fe         MOV  R6,A
B883: 08         INC  R0
B884: e6         MOV  A,@R0
B885: ff         MOV  R7,A
B886: 90 2c bb   MOV  DPTR,#2CBB  source of the register image
B889: 93         MOVC A,@A+DPTR   A = image[index.lo]
B88A: fd         MOV  R5,A
B88B: e4         CLR  A
B88C: 2f         ADD  A,R7
B88D: ff         MOV  R7,A
B88E: ee         MOV  A,R6
B88F: 34 d0      ADDC A,#D0h      destination = 0xD000 + index
B891: 8f 82      MOV  DPL,R7
B893: f5 83      MOV  DPH,A
B895: ed         MOV  A,R5
B896: f0         MOVX @DPTR,A     DSP[0xD000+index] = image[index]
B897: a8 38      MOV  R0,38h      index++
B899: 08         INC  R0
B89A: 06         INC  @R0
B89B: e6         MOV  A,@R0
B89C: 18         DEC  R0
B89D: 70 cb      JNZ  B86A
B89F: 06         INC  @R0
B8A0: 80 c8      SJMP B86A
B8A2: 90 f4 f0   MOV  DPTR,#F4F0  post-copy probe
B8A5: e0         MOVX A,@DPTR
B8A6: 70 0b      JNZ  B8B3
B8A8: 90 f4 73   MOV  DPTR,#F473
B8AB: e0         MOVX A,@DPTR
B8AC: 70 05      JNZ  B8B3
B8AE: 12 de f8   LCALL DEF8       both zero -> default DSP setup
B8B1: 80 0e      SJMP B8C1
B8B3: 90 d0 5a   MOV  DPTR,#D05A  poke path
B8B6: e0         MOVX A,@DPTR
B8B7: 64 06      XRL  A,#06h      DSP[0xD05A] ^= 0x06
B8B9: f0         MOVX @DPTR,A
B8BA: 90 d0 20   MOV  DPTR,#D020
B8BD: e0         MOVX A,@DPTR
B8BE: 54 7f      ANL  A,#7Fh      DSP[0xD020] &= 0x7F
B8C0: f0         MOVX @DPTR,A
B8C1: 05 38      INC  38h          release the local
B8C3: 05 38      INC  38h
B8C5: 22         RET
```

The 113-byte copy is a straight `image[i] -> 0xD000+i`, one DSP register per
byte, with register `0x59` deliberately not written.

### 3.3 `0xBDE7` — start the stream (falls through, no `RET`)

```
BDE7: 15 38      DEC 38h          allocate a 2-byte local (NOT the stream counter)
BDE9: 15 38      DEC 38h
BDEB: a8 38      MOV R0,38h
BDED: e4         CLR A
BDEE: f6         MOV @R0,A
BDEF: 08         INC R0
BDF0: f6         MOV @R0,A
BDF1: c2 af      CLR AFh          EA = 0 (interrupts off)
BDF3: 90 fd fc   MOV DPTR,#FDFC   command latch
BDF6: e0         MOVX A,@DPTR
BDF7: 54 fe      ANL A,#FEh       clear bit 0
BDF9: f0         MOVX @DPTR,A
BDFA: 90 e0 00   MOV DPTR,#E000   DSP command port
BDFD: f0         MOVX @DPTR,A      echo the latch to 0xE000
BDFE: 7e 00      MOV R6,#00h
BE00: 7f 0a      MOV R7,#0Ah      R6:R7 = 0x000A
BE02: 12 d4 37   LCALL D437       bounded wait (only callee: 0xC9D7)
BE05: 12 db b3   LCALL DBB3       DSP mailbox setup (0xD020 |= 3, 0xD05B &= ~2,
                                    0xD06D pulse, 0xD06F = 0x50, 0xD06D = 0xA0/0xB0)
BE08: 74 ff      MOV A,#FFh
BE0A: 90 ff 24   MOV DPTR,#FF24   stream counter HIGH cell
BE0D: f0         MOVX @DPTR,A      0xFF24 = 0xFF
BE0E: a3         INC DPTR
BE0F: f0         MOVX @DPTR,A      0xFF25 = 0xFF   (counter := 0xFFFF)
BE10: 75 2e 01   MOV 2Eh,#01h     IRAM 0x2E = "armed"
BE13: 90 d0 6e   MOV DPTR,#D06E   DSP status
BE16: e0         MOVX A,@DPTR
BE17: f5 2f      MOV 2Fh,A        IRAM 0x2F = status snapshot
BE19: 90 fd fc   MOV DPTR,#FDFC
BE1C: e0         MOVX A,@DPTR
BE1D: 44 01      ORL A,#01h       set bit 0
BE1F: f0         MOVX @DPTR,A
BE20: 90 e0 00   MOV DPTR,#E000
BE23: f0         MOVX @DPTR,A      echo to 0xE000
        (falls through into 0xBE24)
```

Byte string `0xBDE7..0xBE23`:

```
15 38 15 38 a8 38 e4 f6 08 f6 c2 af 90 fd fc e0 54 fe f0 90 e0 00 f0 7e 00
7f 0a 12 d4 37 12 db b3 74 ff 90 ff 24 f0 a3 f0 75 2e 01 90 d0 6e e0 f5 2f
90 fd fc e0 44 01 f0 90 e0 00 f0
```

### 3.4 `0xBE00..0xBEB4` — the stream state machine and the pump

```
BE24: 85 2f 30   MOV 30h,2Fh      prev = cur
BE27: 80 1b      SJMP BE44
BE29: e5 30      MOV A,30h        changed?
BE2B: 65 2f      XRL A,2Fh
BE2D: 20 e2 1c   JB  E2h,BE4C     bit 2 of (prev^cur) -> byte phase
BE30..BE42                        otherwise bump the 16-bit timeout counter and
                                  abandon once it passes 0x7FF8
BE44: 90 d0 6e   MOV DPTR,#D06E   poll
BE47: e0         MOVX A,@DPTR
BE48: f5 2f      MOV 2Fh,A
BE4A: 80 dd      SJMP BE29
BE4C: a8 38      MOV R0,38h       byte phase: local = 0
BE4E: e4         CLR  A
BE4F: f6         MOV  @R0,A
BE50: 08         INC  R0
BE51: f6         MOV  @R0,A
BE52: e5 2f      MOV  A,2Fh
BE54: 30 e3 1c   JNB  E3h,BE73    status bit 3 clear -> no-byte path
BE57: 90 d0 70   MOV  DPTR,#D070  DSP data port
BE5A: e0         MOVX A,@DPTR
BE5B: 54 01      ANL  A,#01h
BE5D: f5 2e      MOV  2Eh,A       2E = accept flag
BE61: 60 c1      JZ   BE24        not accepted -> keep polling
BE63: 90 ff 25   MOV  DPTR,#FF25  ++counter (low)
BE69: 70 2c      JNZ  BE97
BE6B: 90 ff 24   MOV  DPTR,#FF24  ++counter (high)
BE71: 80 24      SJMP BE97
BE73..BE96                        no-byte path: if 2E != 0 the counter still
                                  advances; if 2E == 0 the counter is
                                  re-synchronised from DSP[0xD070]
BE97: 90 ff 24   MOV DPTR,#FF24   PUMP
BE9A: e0         MOVX A,@DPTR      A = counter high
BE9B: fe         MOV  R6,A
BE9C: a3         INC  DPTR
BE9D: e0         MOVX A,@DPTR      A = counter low
BE9E: 24 3b      ADD  A,#3Bh       low += 0x3B
BEA0: f5 82      MOV  DPL,A
BEA2: 74 2e      MOV  A,#2Eh
BEA4: 3e         ADDC A,R6
BEA5: f5 83      MOV  DPH,A        DPTR = 0x2E3B + counter
BEA7: e4         CLR  A
BEA8: 93         MOVC A,@A+DPTR    A = code[0x2E3B + counter]
BEA9: 90 d0 70   MOV  DPTR,#D070
BEAC: f0         MOVX @DPTR,A      DSP data port
BEAD: 02 be 24   LJMP BE24
BEB0: 05 38      INC  38h          abandon path
BEB2: 05 38      INC  38h
BEB4: 22         RET
```

The source base is the immediate pair `ADD A,#3Bh` (`0xBE9E`) / `MOV A,#2Eh`
(`0xBEA2`). There is no register, no XRAM cell and no table lookup in that
path: the only runtime state is the 16-bit counter in XRAM `0xFF24/0xFF25`.

Pump bytes `0xBE97..0xBEAD`:

```
90 ff 24 e0 fe a3 e0 24 3b f5 82 74 2e 3e f5 83 e4 93 90 d0 70 f0 02 be 24
```

### 3.5 First-level callees

| caller | callee | address | what it does |
|---|---|---|---|
| `0xB7C3` | `17CD` ×4 | `0x17CD` | `DPTR += A*B`: `MUL AB; ADD A,DPL; MOV DPL,A; MOV A,B; ADDC A,DPH; MOV DPH,A; RET` |
| `0xB864` | `17CD` ×4 | same | same helper |
| `0xB864` tail | `DEF8` | `0xDEF8` | `D5A3` with `0x5A` in `R5`, `D55C` with `0x20` in `R5`, `AA00` with `R6:R7 = 0x004F:0x7F` — i.e. writes DSP `0xD020`/`0xD05A` through the record mailbox |
| `0xBDE7` | `D437` | `0xD437` | bounded busy-wait; its own only callee is `0xC9D7` |
| `0xBDE7` | `DBB3` | `0xDBB3` | `D020 |= 3`, `D05B &= ~2`, `D06D` pulsed `0,0x20,0,0x20,0,0x20`, `D06F = 0x50`, `D06D = 0xA0, 0xB0` |
| `0xBE97` | — | — | leaf; dispatched by `LJMP 0xBE24` and reached only from within `0xBE00` |

`0xB7C3` has exactly one callee (`0x17CD`, four sites) — it does not call the
mailbox packer, the parameter code or anything else.

Byte strings:

```
17CD: a4 25 82 f5 82 e5 f0 35 83 f5 83 22
DBB3: 90 d0 20 e0 44 03 f0 90 d0 5b e0 54 fd f0 90 d0 6d e4 f0 74 20 f0 e4
      f0 74 20 f0 e4 f0 74 20 f0 90 d0 6f 74 50 f0 90 d0 6d 74 a0 f0 74 b0 f0 22
```

---

## 4. What the three data blobs are

### 4.1 `0x2E2C` — one 16-bit DSP block base, `0xD000`

```
0x2E2C: d0 00      -> 0xD000
```

Read as a big-endian word by `0xB7F1`/`0xB7F5`. The following words are not DSP
bases and are never read:

| index | value | in `0xD000..0xD0FF`? |
|---:|---|---|
| 0 | `0xD000` | **yes** |
| 1 | `0x43B8` | no |
| 2 | `0xFEB8` | no |
| 3 | `0x43C4` | no |
| 4 | `0x0000` | no |
| 5 | `0x43CF` | no |

Because the loop bound is 1, the array behaves as a **1-element array whose
only element is `0xD000`**. It is *not* a table of cabinet bases: it has no
valid second element, and no code indexes it with anything but 0.

### 4.2 `0x2CBB` — a table of DSP register initialisation values

**It is `dsp_init[register_number]`**: 113 bytes, one per DSP register
`0x00..0x70`, copied to `0xD000+register_number` (`0xB896`). Register `0x59` is
skipped on purpose (`0xB87A` `XRL A,#59h`).

```
2CBB: 00 00 00 00 00 00 00 00 07 04 10 00 00 00 00 00
2CCB: 00 00 00 00 00 00 00 00 00 00 00 00 00 00 0B A0
2CDB: E3 00 00 00 00 00 75 DF CF 08 00 0E 06 20 28 0A
2CEB: 02 72 5C 67 53 5C 00 00 00 09 09 14 12 14 05 05
2CFB: 05 7F 05 FF FF 19 1F 0F FF 00 00 00 00 00 00 00
2D0B: 00 00 00 00 00 00 00 00 E0 00 C0 03 03 00 02 00
2D1B: 3F E7 FE FF FF 00 0B 01 00 00 00 00 04 00 00 00
2D2B: 00
```

Three independent reasons it is a register map and not cabinet voicing:

1. Its destination is the DSP *register* window, one byte per register index,
   with a deliberate hole at register `0x59`.
2. Bytes inside it are later treated as control fields, not as payload:
   `0xD020` (`= 0xE3`) has bit 7 cleared at `0xB8BE`, bits 0–1 set at `0xDBB6`,
   bits 4/6 rewritten at `0xAA15`; `0xD05A` (`= 0xC0`) has `0x06` XORed at
   `0xB8B7` and bit 5 polled four times at `0x9EA9`–`0x9EC1`; `0xD05B` (`= 0x03`)
   has bit 1 cleared at `0xDBBD`.
3. It is shared across products whose cabinet sets differ: 91/113 bytes are
   identical in `gsp1101_v20.bin`, `c48_fw.bin` and `c63_fw.bin`
   (`agent_desc_evidence.py` §7), and 113/113 identical between the two driver
   copies inside the RP500 image itself.

### 4.3 `0x2E3B` — a 24-byte command/descriptor byte stream

```
c9 12 12 34 12 10 00 09 01 01 0c 50 0a 20 01 00
12 ab 02 0a ed 02 00 1f
```

Streamed one byte per handshake to DSP `0xD070`. The length 24 is a software
decision: byte 25 at `0x2E53` is `0xE6`, ordinary data, and there is no
terminator in the blob (the s3b simulator run measured the counter stopping at
`0x0018`). These exact 24 bytes occur exactly twice in the 1 MiB image — bank
15 `0x2E3B` and bank 14 `0x2DC2` — and nowhere else.

Structure is *not* decoded here. It splits evenly into eight 3-byte groups
(`C9 12 12 | 34 12 10 | 00 09 01 | 01 0C 50 | 0A 20 01 | 00 12 AB | 02 0A ED |
02 00 1F`) and the 15-byte body `12 12 34 12 10 00 09 01 01 0C 50 0A 20 01 00`
is shared with the GSP family (17/24 bytes identical), but what the DSP does
with it is not determined from firmware.

---

## 5. (a) fixed stream vs (b) per-cab group — the evidence

**(a) A fixed descriptor stream, with `CAB_TYPE` only as a parameter.**

| # | test | result |
|---|---|---|
| 1 | How many times is the record-base table `0x2E2C` indexed? | once, with index 0 (`0xB7D5` bound = 1, `0xB7C9` zeroing) |
| 2 | How many writers of the record **base** field `0xFE4D/0xFE4E` exist? | exactly two sites, `0xB7F7`/`0xB80B`+`0xB80E` and the bank-14 twin `0x9767`/`0x977B`+`0x977E`; all 30 computed accesses to `0xFE4D+5i` in bank 15 are reads |
| 2b | Are the other record fields (`+2`,`+3`,`+4`) static? | no — the mailbox code rewrites them (`0x8C9C`, `0x9468`, `0x9BB8`, `0x9F62` set `+2`; `0x9EED` sets `+3`; `0x9486`, `0x9EFD`, `0x9F80` set `+4`). The slot's *address* never changes; only its flags are cycled |
| 3 | Is the pump source ever computed? | no; `ADD A,#3Bh` / `MOV A,#2Eh` are immediates at `0xBE9E`/`0xBEA2` |
| 4 | Is the register-image source ever computed? | no; `MOV DPTR,#2CBBh` at `0xB886` |
| 5 | Does the 24-byte descriptor exist in more than one variant? | no; 2 occurrences in 1 MiB, both copies of the same driver |
| 6 | Does the 113-byte image exist in more than one variant? | no; 2 occurrences (`0x2C80`, `0x2CBB`) |
| 7 | Is there a table of ≥8 DSP-window bases that could be a cab table? | no; the only `0xD0xx` runs in the image are the `POP nn` epilogue `d0 07 d0 06 …` at `0x299F`/`0x2A1C` in every bank, which is code |
| 8 | Does any code compare a 16-bit value with the cab-id range `0x23A..0x272`? | no (`94 3A` / `94 72` occur only at `b5:935C`, `b8:7BA1`, `b13:8285`, none in a cab test) |
| 9 | Can the builder read a cab value? | no; it reads no XRAM before `0xB80B`; its only input is the IRAM local at `0x38/0x39` |
| 10 | Can the descriptor be re-sent on a preset change? | no; all six call sites are in the two start-up routines (§2) |

The counter-hypothesis (b) would require, at minimum, a writer that stores
something other than `0x2E2C[0]` into `0xFE4D`, and a bound other than 1 in
`0xB7D5`. Neither exists in this image, in any of the 16 banks.

---

## 6. If there were a per-cab base: table, stride, count, mapping

There is none, so the answer to "give the table address, stride, count and the
`CAB_TYPE` mapping" is: **not applicable — the mapping does not exist.**

What does exist, stated precisely so the negative is checkable:

* **Base table**: `0x2E2C` (bank 15) / `0x2D09` (bank 14), stride 2 bytes,
  big-endian, **count 1**, value `0xD000`.
* **Record array**: `0xFE4D`, stride 5 bytes (`{base_be16, 0xFF, 0x00, 0x00}`),
  **count 1** record ever written.
* **Register image**: `0x2CBB` / `0x2C80`, stride 1 byte into `0xD000+i`,
  **count 113**, index `0x59` skipped.
* **Descriptor stream**: `0x2E3B` / `0x2DC2`, **length 24**, count 1.
* **`CAB_TYPE`**: parameter index 25 of the 104-entry array at bank 6 `0xC563`
  (stride 18). Its runtime value is a cab id, not an index into any of the
  above.

For completeness, if someone later needs the cab vocabulary: the 28 cabinet
**names** are in bank 4 `0x478E` (see `agent_rp500_cab_tables.md`), and the
corresponding 16-bit cab ids are 570…626; a cab value of `585` (`CAIO4X12` /
`DIGISPKR`) appears in the edit buffer as the 3-byte cell `00 02 49`
(`2026-11-11_s3b_cab_trigger.md`). None of those addresses is read by
`0xB7C3`, `0xB864`, `0xBDE7` or `0xBE97`.

---

## 7. Every XRAM cell the builder writes

Builder = `0xB7C3..0xB8C5` (prologue + record build + register-image copy +
post-copy poke), with `index = 0`.

| cell | written at | value (index 0) | holds |
|---|---|---|---|
| `0xFE4D + 5i + 0` | `0xB80B` | `0xD0` | record base, **high** byte |
| `0xFE4D + 5i + 1` | `0xB80E` | `0x00` | record base, **low** byte |
| `0xFE4D + 5i + 2` | `0xB83F` | `0xFF` | record `+2` (state / armed) |
| `0xFE4D + 5i + 3` | `0xB829` | `0x00` | record `+3` |
| `0xFE4D + 5i + 4` | `0xB854` | `0x00` | record `+4` |
| `0xD000 + i` | `0xB896` | `image[i]` | DSP register `i`; `i = 0x00..0x70`, `i ≠ 0x59` |
| `0xD05A` | `0xB8B9` | `read ^ 0x06` | only when `0xF4F0 ≠ 0` **or** `0xF473 ≠ 0` |
| `0xD020` | `0xB8C0` | `read & 0x7F` | only when `0xF4F0 ≠ 0` **or** `0xF473 ≠ 0` |

With `i = 0` the five record cells are exactly `0xFE4D = D0`,
`0xFE4E = 00`, `0xFE4F = FF`, `0xFE50 = 00`, `0xFE51 = 00`.

Those are the **initial** values. The mailbox code later rewrites the flag
fields of the same slot (`+2` at `0x8C9C`/`0x9468`/`0x9BB8`/`0x9F62`, `+3` at
`0x9EED`, `+4` at `0x9486`/`0x9EFD`/`0x9F80`) but never the base: all 30
computed accesses to `0xFE4D+5i` are reads (`agent_desc_evidence.py` §4).

The register-image part is 113 writes: `0xD000`–`0xD070` except `0xD059`.
Full destination/value map:

| dst | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | A | B | C | D | E | F |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `0xD000` | 00 | 00 | 00 | 00 | 00 | 00 | 00 | 00 | 07 | 04 | 10 | 00 | 00 | 00 | 00 | 00 |
| `0xD010` | 00 | 00 | 00 | 00 | 00 | 00 | 00 | 00 | 00 | 00 | 00 | 00 | 00 | 00 | 0B | A0 |
| `0xD020` | E3 | 00 | 00 | 00 | 00 | 00 | 75 | DF | CF | 08 | 00 | 0E | 06 | 20 | 28 | 0A |
| `0xD030` | 02 | 72 | 5C | 67 | 53 | 5C | 00 | 00 | 00 | 09 | 09 | 14 | 12 | 14 | 05 | 05 |
| `0xD040` | 05 | 7F | 05 | FF | FF | 19 | 1F | 0F | FF | 00 | 00 | 00 | 00 | 00 | 00 | 00 |
| `0xD050` | 00 | 00 | 00 | 00 | 00 | 00 | 00 | 00 | E0 | 00 | C0 | 03 | 03 | 00 | 02 | 00 |
| `0xD060` | 3F | E7 | FE | FF | FF | 00 | 0B | 01 | 00 | 00 | 00 | 00 | 04 | 00 | 00 | 00 |
| `0xD070` | 00 | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — |

(`0xD059` is the one cell in `0xD000..0xD070` that is **not** written here.)

The builder also reads two XRAM cells that it does not write: `0xF4F0` and
`0xF473` (`0xB8A5`, `0xB8AB`).

---

## 8. Proven / inferred / not demonstrated

### Proven (byte-level, reproducible)

1. The record build at `0xB7C3` allocates its own 16-bit index at IRAM
   `[0x38]/[0x39]`, zeroes it (`0xB7C9`–`0xB7CC`), and compares it against
   **1** (`0xB7D5` = `94 01`, `0xB7D8` = `94 00`). The index is therefore 0.
2. `0xB7E0` is `25 E0` = `ADD A,ACC` (a left shift), so the table base really is
   `0x2E2C + 2*index` and not `0x2F0C`.
3. `0x2E2C[0] = 0xD000` (bytes `d0 00`).
4. The 5-byte record written is `{0xD0,0x00,0xFF,0x00,0x00}` at
   `0xFE4D..0xFE51`, index 0 only.
5. The record **base** field (`0xFE4D`/`0xFE4E`) has exactly two writers in the
   whole image: bank 15 `0xB7F7` + `0xB80B`/`0xB80E` and bank 14 `0x9767` +
   `0x977B`/`0x977E`.
   All 30 computed `0xFE4D+5i` accesses in bank 15 are reads; the `+2`,`+3`,`+4`
   fields are rewritten by the mailbox code at `0x8C9C`, `0x9468`, `0x9BB8`,
   `0x9EED`, `0x9F62`, `0x9486`, `0x9EFD`, `0x9F80`.
6. `0xB864` copies `0x2CBB[i] -> 0xD000+i` for `i = 0..0x70`, skipping `0x59`.
7. `0xBDE7` sets XRAM `0xFF24/0xFF25 = 0xFFFF`, arms IRAM `0x2E`, and toggles
   bit 0 of the `0xFDFC` latch out to `0xE000`.
8. The pump at `0xBEA8` reads `code[0x2E3B + counter]` and writes it to
   `0xD070`; both the base (`3B`,`2E`) and the port are immediates.
9. The 24-byte descriptor and the 113-byte register image each occur exactly
   twice in the 1 MiB image (bank 14 + bank 15 driver copies).
10. `0xB7C3` has exactly 3 call sites (`0x8A9D`, `0x8B04`, `0xCBF0`) and
    `0xBDE7` exactly 3 (`0x8AB3`, `0xCC03`, `0xCC13`), all in bank 15.
11. `CAB_TYPE` sits at bank 6 `0xC725`, index 25 of a 104-entry, 18-byte-stride
    name array starting at `0xC563`.
12. Bank 14's driver writes the same `0xD000` base (table `0x2D09`) and copies
    the identical 113 bytes from `0x2C80`.

### Inferred

1. The five byte cells are a **record** `{ptr16, flag, flag, x, x}`:
   `0xB6A9` loads `0xFE4D+5i` as a big-endian 16-bit value into `0xFE43/0xFE44`
   (`0xB6B6`–`0xB6D1`) and then touches `ptr+0x4C…+0x4F`, `ptr+0x50`,
   `ptr+0x57`; `0x9D44` at `0x9EC5`–`0x9ED9` loads the same pair and computes
   `ptr+0x15`; `0x9F11` reads `0xFE50+5i`/`0xFE4F+5i` (`0x9F38`, `0x9F49`) and
   writes `0xFE4F+5i`/`0xFE51+5i` (`0x9F62`, `0x9F80`). With `ptr = 0xD000`
   the computed addresses `0xD015`, `0xD04C…0xD050` and `0xD057` are all DSP
   registers — which is why `0xD000` is read as a DSP base and not as an XRAM
   pointer.
2. The builder runs **once at start-up**, because it is reached only from
   `0xCBC4` (preceded in the same routine by `0xD6C0`–`0xD6DA`, which clear
   `0xE200/0xE400/0xEE00/0xE600`, set `0xFDFC = 0xC4` and write `0xE000`)
   and from `0x89D2` (called only from `0xCBC4`), and the code after `0xCBC4`
   in that routine settles into a `SJMP` self-loop at `0xD6F1`.
3. `0xD000..0xD070` is the DSP's register page and `0xD070` its byte/command
   port, because the same window carries the 113-byte register image, the
   streamed descriptor, and the handshake bits (`0xD06E` bit 2/3,
   `0xD070` bit 0).
4. `0xFF24/0xFF25` is a byte offset into the descriptor because it is
   incremented once per accepted byte and added to the source base at
   `0xBE9E`–`0xBEA5`.
5. `CAB_TYPE`'s runtime value (a cab id in 570…626) is delivered to the DSP
   as a normal parameter later, not here, because nothing in this path can
   carry it.

### Not demonstrated

1. **What the DSP does with the 24-byte descriptor or the 113-byte register
   image.** Neither structure is decoded; the DSP's own cab tables (if any)
   are not in the 8051 image.
2. **The route by which `CAB_TYPE` reaches the DSP.** The parameter plumbing
   (index → mailbox record → `0xD04C…0xD050`) was not traced end-to-end here.
   The RP500 parameter *record* table is still unmapped, as the parent session
   noted.
3. **That the RP500's DSP even switches cab voicing.** The firmware-side
   evidence says only that one fixed blob is sent; whether the AudioDNA2 holds
   28 voicings internally is a chip-level fact.
4. **The caller of the routine containing `0xD6E3`.** No function record covers
   it in `2026-12-01_bank15_functions.tsv`, and no `LCALL`/`LJMP` to `0xD6B4`
   exists, so the entry path is unresolved; only the *order* (init, then
   `SJMP` self-loop) is established.
5. **Runtime behaviour.** Nothing was executed; the uCsim observations quoted in
   `2026-11-11_s3b_cab_trigger.md` are prior evidence, not repeated here.

---

## 9. Corrections to the task brief

1. **"writes XRAM `0xFE40..0xFE51`"** — the builder writes only
   `0xFE4D..0xFE51`. `0xFE40`–`0xFE44` belong to the mailbox packer `0xB6A9`
   (`0xB6B0`, `0xB6DB`, `0xB710`, `0xB741`, `0xB764`, `0xB78A`, `0xB7A7`,
   `0xB79F`, `0xB7AE`); `0xFE45`–`0xFE4C` to other code. Verified by a literal
   `MOV DPTR,#FE4x` sweep over all 16 banks (`agent_desc_evidence.py` §8).
2. **"the builder is `0xB7DC`"** — `0xB7C3` is the entry; `0xB7DC` is the
   `LJMP 0xB864` that skips the record build once the index has advanced to 1.
3. **"0x2CBB is special-cased"** — `0x2CBB` is the *source* (an immediate) and
   is not special-cased; the special case is the *destination* `0xD059`, which
   is skipped by the `XRL A,#59h` test at `0xB87A`.
4. **"reads a code table near `0x2E2C`/`0x2E3B`"** — they are two different
   things: `0x2E2C` is a 16-bit word table (only element 0 is used) and
   `0x2E3B` is a byte stream. They are not two views of one table.
5. **`0xB864` destination** — `0xD000+i`, not `0xD020+i`.

---

## 10. Reproduce

```powershell
cd reverse-all
python 04_analysis_scripts\agent_desc_disasm.py      # annotated listing
python 04_analysis_scripts\agent_desc_evidence.py    # every scan, every table
```

Both scripts read only `01_source_firmware/rp500_v20.bin` and
`08_ghidra_banks/rp500_v20_bank{14,15}.bin` and print deterministic text.
`agent_desc_evidence.py` also cross-checks `gsp1101_v20.bin`, `c48_fw.bin` and
`c63_fw.bin` by locating each blob from an anchor inside the RP500's own copy
(no fixed offsets assumed).

---

## 11. Artifacts added

* `04_analysis_scripts/agent_desc_disasm.py`
* `04_analysis_scripts/agent_desc_evidence.py`
* `05_evidence/agent_desc_report.md` (this file)

No tracked file was modified; nothing was committed.
