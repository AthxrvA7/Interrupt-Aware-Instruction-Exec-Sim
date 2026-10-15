# Interrupt-Aware Instruction Execution Simulator

*Computer Organization & Architecture course project*

A software model of a small CPU that runs a program and accepts prioritized interrupts while it runs.
On each interrupt it saves and restores the CPU state and looks up the handler in an interrupt vector table,
and it measures the service overhead of every interrupt in clock cycles.

## Quick start

Python 3.8 or newer is needed. The simulator itself uses only the standard library.
The charts need matplotlib:

```
pip install -r requirements.txt
```

| What | Command |
|---|---|
| list the scenarios | `python main.py list` |
| run one scenario | `python main.py run scenarios/04_nested.json` |
| run it one step at a time (Enter = next, r = registers, c = continue) | `python main.py run scenarios/02_single_interrupt.json --step` |
| override the context-save mode | `python main.py run scenarios/02_single_interrupt.json --mode full` |
| save a timeline chart and CSV logs to `output/` | `python main.py run scenarios/08_busy_system.json --chart --csv` |
| minimal vs full context save | `python main.py compare scenarios/08_busy_system.json --chart` |
| overhead vs interrupt-rate experiment | `python main.py sweep --chart` |
| formal test-case table (18 cases) | `python main.py test` |
| unit tests (34 tests) | `python -m unittest discover -s tests -v` |

Add `--no-color` to any command if the terminal shows strange characters.

## How it works

```
 program.asm ──► Assembler ──► Memory [ IVT 0x000 | code 0x010 | ISRs 0x060 | data 0x180 | stack 0x1C0-0x1FF ]
                                   ▲
 scenario.json ──► Interrupt Controller (8259A-style: IRR / IMR / ISR, IRQ0 = highest)
   (device events)                 │ INTR
                                   ▼
           CPU: [check interrupt] → fetch → decode → execute → repeat
                    │ yes: acknowledge → read IVT → push context → clear IE → jump to ISR
                    ▼                                     ... ISR ... IRET → pop context → EOI
           Cycle meter: main / ISR body / entry overhead / exit overhead
                                   ▼
              trace, interrupt log, overhead report, integrity check, charts
```

- **Registers:** R0–R7 (16-bit), PC, SP, FLAGS = {Z, N, C, IE}
- **Instruction format:** 32 bits, `opcode(8) | rd(4) | rs(4) | imm/address(16)`
- **Instruction set:**
  - NOP, HALT
  - MOVI, MOV, LOAD, STORE
  - ADD, ADDI, SUB, SUBI, CMP, CMPI
  - JMP, JZ, JNZ, CALL, RET, PUSH, POP
  - EI, DI, INT, IRET, OUT
- **IVT:** 16 entries at 0x000–0x00F. Vectors 0–7 are the hardware IRQs; 8–15 are for `INT n`.
- **Context save modes:**
  - `minimal` pushes PC and FLAGS (like the 8086)
  - `full` also pushes R0–R7

## Project layout

```
main.py                 command-line program
simulator/
  isa.py                instruction set, instruction format, cycle costs
  assembler.py          two-pass assembler (labels, .org, .vector, .word)
  pic.py                interrupt controller (IRR, IMR, ISR, priority resolver)
  cpu.py                CPU, interrupt cycle, context save/restore, cycle accounting
  scenario.py           loads scenario JSON, integrity check
  display.py            console output
  experiments.py        overhead-vs-rate sweep
  visualize.py          charts (matplotlib)
  testcases.py          the 18 formal test cases
programs/               assembly programs (demo, critical section, software INT, unsafe ISR, faults, workload)
scenarios/              16 scenario files (device events, mode, masks)
tests/                  unit tests
docs/                   decision log, literature notes, test log
output/                 generated charts and CSV files
```

## Changing an input during the demo

1. **Move an interrupt in time:** open `scenarios/02_single_interrupt.json`, change `"cycle": 32` to,
   say, `50`, and run it again.
2. **Change priority behaviour:** in `04_nested.json`, change the timer from `"irq": 0` to `"irq": 7`.
   IRQ7 has lower priority than IRQ5, so it can no longer pre-empt the disk ISR; it waits instead.
3. **Mask a line:** add `"masked": [0]` to a scenario.
4. **Change the program:** in `programs/demo.asm`, change `CMPI R1, 21` to `CMPI R1, 11`.
   The result becomes 55.
5. **Remove a vector:** delete the `.vector 1, kbd_isr` line. IRQ1 then becomes "unmapped".
