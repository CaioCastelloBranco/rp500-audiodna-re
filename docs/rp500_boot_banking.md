# RP500 boot, banking and initialisation

**Status:** Phase 2, first subsystem page. Static analysis; nothing flashed.
**Images:** `rp500_v20.bin`. **Tools:** Ghidra 12.2 + Keil8051, `d51`.
**Related:** `rp500_dsp_driver.md` (DSP), `2026-12-01_fragment_merge.md` (map).

---

## 1. The memory model

- 16 × 64 KB code banks in the 1 MB image. The **low nibble of P1 selects the
  bank**: `0xF0` = bank 0 … `0xFF` = bank 15.
- A 16-entry select table sits at `0x0200`, stride 8:

```
0x0200: 75 90 F0   MOV P1,#F0h
0x0203: 22         RET
0x0204: FF FF FF FF          (padding to the next entry)
0x0208: 75 90 F1   MOV P1,#F1h
...
0x0278: 75 90 FF   MOV P1,#FFh
```

Each entry is callable (`LCALL 0x0200 + 8·bank`) and returns with the bank
selected.

**But the table is barely used.** A whole-image scan finds only **three**
static `LCALL` sites into it (bank 6 → `0x0208`, bank 6 → `0x0218`,
bank 7 → `0x0230`). Banking is overwhelmingly done by writing P1 directly:

| `MOV P1,#imm` | Count |
|---|---:|
| `0xFF` (bank 15) | 50 |
| `0xFC` / `0xFE` (boot/bank probe) | 32 / 32 |
| `0xF0`–`0xFB` (banks 0–11) | 16 each |
| `0xFD`, `0xF9`, `0xFB` | 19, 17, 17 |

So bank switches are **inline P1 writes at the call site**, not a call
convention through the table. That matters for the cross-product diff: the
table is a convenience, not the mechanism.

## 2. The reset path

```
0x0000: EA        MOV A,R2      ; byte 0 doubles as the 0xEA bank signature
0x0001: 00        NOP
0x0002: 02 00 6B  LJMP 006B
```

`0x0000` is chosen so the first byte is both a valid instruction and the
`0xEA` signature used by the bank probe.

### 2.1 The bank probe — `0x006B`

```
0x006B: 75 90 FF   MOV P1,#FFh        ; deselect / bank 15
0x006E: 75 86 00   MOV 86h,#00h       ; SFR 0x86 = 0
0x0071: 90 00 00   MOV DPTR,#0000h
0x0074: E4         CLR A
0x0075: 93         MOVC A,@A+DPTR     ; read byte 0
0x0076: C2 D7      CLR CY
0x0078: 94 EA      SUBB A,#EAh
0x007A: 60 24      JZ 00A0            ; signature OK -> 0x22FB
         ...                            ; mismatch path:
0x007C: 75 90 FC   MOV P1,#FCh
0x007F: 90 D0 1E   MOV DPTR,#D01Eh
0x0082: 74 08      MOV A,#08h
0x0084: F0         MOVX @DPTR,A        ; DSP register D01E
0x008B: C2 AF      CLR AFh             ; interrupts off
0x008D: 90 D0 1F   MOV DPTR,#D01Fh
0x0090: 74 A0      MOV A,#A0h
0x0092: F0         MOVX @DPTR,A        ; DSP register D01F
0x0093: 75 90 FE   MOV P1,#FEh
0x0097: 75 38 00   MOV 38h,#00h
0x009A: 75 81 3F   MOV SP,#3Fh
0x009D: 02 22 F8   LJMP 22F8           ; mismatch handler -> LJMP 03B3
```

On success:

```
0x00A0: 02 22 FB   LJMP 22FB
```

## 3. Bootstrap — `0x22FB`

```
0x22FB: 90 D0 1F   MOV DPTR,#D01Fh
0x22FE: 74 A0      MOV A,#A0h
0x2300: F0         MOVX @DPTR,A        ; DSP register D01F = 0xA0
0x2301: 90 F0 00   MOV DPTR,#F000h
0x2304: 7A 10      MOV R2,#10h
0x2306: 7B 00      MOV R3,#00h
0x2309: E4         CLR A
0x230A: F0         MOVX @DPTR,A        ; clear XRAM F000..F1FF (4 KB)
0x230B: A3         INC DPTR
0x230C: DB FC      DJNZ R3,230A
0x230E: DA FA      DJNZ R2,230A
0x2310: 78 FE      MOV R0,#FEh
0x2312: E4         CLR A
0x2313: F6         MOV @R0,A           ; clear IRAM 0x00..0xFE
0x2314: D8 FD      DJNZ R0,2313
0x2316: 75 38 00   MOV 38h,#00h       ; the IRAM pointer used everywhere
0x2319: 75 81 3F   MOV SP,#3Fh
0x231C: 02 24 2B   LJMP 242B
```

The `0xD01F ← 0xA0` write is the one that was once mistaken for a DSP stream
command (C10). It is a register write in the boot path.

## 4. C51 initialiser — `0x242B`

`0x242B` is the Keil **C51 start-up interpreter**:

```
0x242B: 90 00 0E   MOV DPTR,#000Eh     ; init descriptor table
0x242E: E4         CLR A
0x242F: 7E 01      MOV R6,#01h
0x2431: 93         MOVC A,@A+DPTR      ; read a descriptor byte
...
```

The interpreter (`0x23F3`–`0x246E`) walks a compact descriptor stream and
copies initial values into IDATA (`MOV @R0`) or XDATA (`MOVX @R0`), with a
bit-field form that sets or clears individual bits using the mask table at
`0x2423` (`01 02 04 08 10 20 40 80`).

The descriptor table starts at **`0x000E`** — inside the interrupt-vector
region. That is legal for Keil (the table is read with `MOVC`), but it means the
low 64 bytes are **shared between the vector area and initialisation data**, so
a naive vector table reading there is wrong.

## 5. Interrupt area — partially open

The bytes at the classic vector offsets are:

| Offset | Bytes | Reading |
|---|---|---|
| `0x0003` | `53 91 DF 32` | `ANL P1,#DFh` ; `RETI` — a real 4-byte handler |
| `0x000B` | `02 23 4E` | `LJMP 0x234E` |
| `0x0013` | `91 00 00 00 AF 90 22` | `ACALL 0x0400` ; `NOP NOP` ; `MOV R7,P1` ; `RET` |
| `0x0023` | `02 29 43` | `LJMP 0x2943`, with an inline handler at `0x0026` (`ANL P1,#EFh` ; `ORL 87h,#1` ; `RETI`) |
| `0x003B` | `02 29 C0` | `LJMP 0x29C0` |

Because the same region holds the C51 init table from `0x000E`, the vector map
cannot be assigned by offset alone.

**What is enabled** (whole-image scan of IE/IP and bit operations):

| Evidence | Where | Reading |
|---|---|---|
| `MOV IE,#38h` | banks 5, 7, 15 | `ET2 \| ES \| ET1` (8052-style: timer 2, serial, timer 1) |
| `MOV IE,#14h` | bank 11 | `ES \| EX1` |
| `SETB/CLR EA` (`0xAF`) | every bank | global enable toggling around critical sections |
| `SETB/CLR ES` (`0xAC`) | banks 7, 13, 14, 15 | serial interrupt used |
| `SETB ET2` (`0xAD`) | banks 11, 13, 15 | timer 2 used |
| bit `0xAE` toggles | banks 7, 14, 15 | an additional interrupt source (derivative-specific) |
| `MOV IP,#7Fh/67h/FBh/10h/50h` | banks 7, 9, 12, 14, 15 | priority configuration |

So serial, timer 1, timer 2 and at least one additional source are in use — this
is an 8052-class core, not a bare 8051.

**Still open:** assigning each source to a specific vector/handler. The low
region is shared with the C51 init table, so the mapping needs the init
descriptor parsed first; the handler bodies at `0x234E`, `0x2943`, `0x29C0` are
the candidates.

## 6. Summary of the verified chain

```
reset 0x0000 (EA 00 02 00 6B)
  -> 0x006B  bank probe (signature 0xEA, P1 latch, 0xD01E/0xD01F)
  -> 0x22FB  bootstrap (D01F=0xA0, clear XRAM F000-F1FF, clear IRAM, SP=3F)
  -> 0x242B  C51 init interpreter, descriptor table at 0x000E
  -> 0x234E / 0x2943 / 0x29C0  handlers (partially open)
```

## 7. Reproduce

```powershell
python -c "import sys;sys.path.insert(0,'04_analysis_scripts');from d51 import disasm;..."
# or use the Ghidra project with DecompileAt.java at 0x006B / 0x22FB / 0x242B
```

## 8. Open questions

1. Assign each enabled interrupt source (serial, timer 1, timer 2, the `0xAE`
   source) to its vector and handler — the enable bits are known, the mapping is
   not, because the vector area doubles as the C51 init table.
2. The exact C51 init descriptor format at `0x000E` (partially decoded: IDATA,
   XDATA and bit-field forms).
3. Why only three static uses of the `0x0200` bank table — is it vestigial, or
   used through computed calls?
