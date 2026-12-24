# Interrupt-Aware Instruction Execution Simulator: source

This folder holds the simulator itself. See the [main README](../README.md) for an overview, example output and findings.

## Run

```bash
python main.py run scenarios/04_nested.json                  # full run
python main.py run scenarios/02_single_interrupt.json --step # Enter = next step, r = registers, c = continue, q = quit
python main.py test                                          # 18 test cases
python -m unittest discover -s tests                         # 34 unit tests
```

| Command | What it does |
|---|---|
| `python main.py list` | List the scenarios |
| `python main.py run <scenario> --mode full` | Override the context-save mode |
| `python main.py run <scenario> --chart --csv` | Save a timeline chart and CSV logs to `output/` |
| `python main.py compare <scenario>` | Minimal versus full context save |
| `python main.py sweep --chart` | Overhead versus interrupt-rate experiment |

Only the standard library is needed; `pip install -r requirements.txt` adds matplotlib for charts.

## Machine summary

- **Registers:** R0–R7 (16-bit), PC, SP, FLAGS = {Z, N, C, IE}
- **Memory:** 512 words. IVT at 0x000–0x00F, code from 0x010, handlers from 0x060, data from 0x180, stack 0x1C0–0x1FF.
- **Instruction format:** 32 bits, `opcode(8) | rd(4) | rs(4) | imm/address(16)`
- **Instructions:**
  - NOP, HALT
  - MOVI, MOV, LOAD, STORE
  - ADD, ADDI, SUB, SUBI, CMP, CMPI
  - JMP, JZ, JNZ, CALL, RET, PUSH, POP
  - EI, DI, INT, IRET, OUT
- **Interrupt controller:** IRQ0–IRQ7, fixed priority (IRQ0 highest), mask register, fully nested mode.
- **Context save:** `minimal` pushes PC and FLAGS; `full` also pushes R0–R7.

## Assembly syntax

```asm
.vector 1, kbd_isr      ; IVT[1] = address of kbd_isr
.org 0x010              ; place following code at 0x010
start:  MOVI R0, 0      ; comments start with ;
        EI
        HALT
count:  .word 0         ; one data word
```

## Scenarios

| File | Shows |
|---|---|
| `01_no_interrupts` | Baseline run |
| `02_single_interrupt` | One keyboard interrupt, step by step |
| `03_priority` | Two simultaneous requests; the higher priority goes first |
| `04_nested` | Timer pre-empts the disk handler |
| `05_pending_lower` | Lower priority waits for a running handler |
| `06_masked` | Masked line is never serviced |
| `07_critical_section` | Request waits through a `DI … EI` region |
| `08_busy_system` | Periodic timer plus several devices |
| `09_software_int` | Software interrupt `INT 8` |
| `10`–`16` | Edge cases and invalid input: unmapped vector, non-existent IRQ, unsafe handler, repeated request, invalid opcode, stack overflow, assembler error |

## Docs

- `docs/DECISIONS.md`: design decisions and their trade-offs
- `docs/LITERATURE.md`: sources and what each contributed
- `docs/TEST_LOG.md`: hand derivations of every expected test value
