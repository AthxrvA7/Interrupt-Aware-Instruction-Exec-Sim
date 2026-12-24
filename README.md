# Interrupt-Aware Instruction Execution Simulator

A cycle-level CPU simulator for studying how processors handle interrupts. It runs a program on a small simulated CPU, and devices interrupt it at chosen moments. On each interrupt it:

- decides which request wins by priority, through a model of the Intel 8259A interrupt controller
- looks up the handler in an **interrupt vector table**
- saves and restores the CPU state
- counts exactly how many clock cycles the interrupt cost

Every step is printed as a trace, so you can watch an interrupt go from request to return, one instruction at a time.

![Python](https://img.shields.io/badge/python-3-blue) ![Dependencies](https://img.shields.io/badge/dependencies-standard%20library-brightgreen) ![Tests](https://img.shields.io/badge/tests-18%20cases%20%2B%2034%20unit-success)

---

## Features

- **Instruction execution:** a 16-bit CPU with eight registers, a stack and flags, running its own assembly language (24 instructions, fixed 32-bit format) through a two-pass assembler.
- **Prioritized interrupts:** an 8259A-style controller with Interrupt Request, Mask and In-Service registers. IRQ0 has the highest priority, and lines can be masked.
- **Nested interrupts:** a higher-priority device can pre-empt a running handler once that handler re-enables interrupts.
- **Interrupt vector table:** 16 vectors, IRQ0–7 for hardware and `INT 8`–`INT 15` for software interrupts. Empty entries are ignored safely.
- **Context save and restore** in two modes:
  - `minimal`: PC and FLAGS
  - `full`: PC, FLAGS and R0–R7
- **Overhead measurement:** every clock cycle is booked to the main program, a handler body, or interrupt overhead. From that it reports latency, response time and overhead %.
- **Correctness check:** each run is compared with the same program run without interrupts; registers and results must match exactly.
- **Step mode:** press Enter to advance one step and inspect the registers and controller state at any point.
- **Charts and CSV export:** timelines, cost breakdowns and an overhead-versus-interrupt-rate sweep.

---

## Quick start

Requires Python 3. The simulator uses only the standard library; `matplotlib` is needed only for charts.

```bash
git clone https://github.com/AthxrvA7/Interrupt-Aware-Instruction-Exec-Sim.git
cd "Interrupt-Aware-Instruction-Exec-Sim/Source Code"

python main.py run scenarios/04_nested.json                  # full run with trace and report
python main.py run scenarios/02_single_interrupt.json --step # step through with Enter
python main.py test                                          # 18 test cases
```

Optional, for charts:

```bash
pip install -r requirements.txt
```

### Commands

| Command | What it does |
|---|---|
| `python main.py list` | List all scenarios |
| `python main.py run <scenario>` | Run a scenario and print the trace, interrupt log, overhead report and final state |
| `python main.py run <scenario> --step` | Step mode: **Enter** next step, **r** show registers, **c** run to end, **q** quit |
| `python main.py run <scenario> --mode full` | Override the context-save mode (`minimal` or `full`) |
| `python main.py run <scenario> --chart --csv` | Also save a timeline chart and CSV logs to `output/` |
| `python main.py compare <scenario>` | Compare minimal and full context saving side by side |
| `python main.py sweep --chart` | Measure overhead across a range of timer-interrupt rates |
| `python main.py test` | Run the 18 test cases, comparing expected and obtained values |
| `python -m unittest discover -s tests` | Run the 34 unit tests |

Add `--no-color` if your terminal doesn't support colours. On Windows, use `py` if `python` isn't recognised.

---

## Example

A keyboard interrupt (IRQ1) arrives at cycle 32, in the middle of a 2-cycle `JNZ`:

```
 CYCLE +CYC  PC    EVENT                                          DETAIL
     33       013   >> IRQ1 requested (at cycle 32)                eligible
     33    2  013   >> IRQ1 accepted, interrupting main program    waited 1 cycle(s); PIC: IRR->ISR (INTA)
     35    2  013   >> IVT[1] -> ISR at 0x066                      read from address 0x001
     37    4  013   >> context saved (2 words)                     PC, FLAGS -> stack, SP=0x1FE
     ...             (handler runs: reads key code 65 and writes it to port 2)
     50    5  06A   >> IRET: IRQ1 done, 2 words restored           EOI sent, back to main program at 0x013
```

A disk interrupt (IRQ5) pre-empted by the timer (IRQ0), from `scenarios/04_nested.json`:

```
  # INT    RAISED ACCEPT LATENCY  ISR@  DONE ENTRY  BODY  EXIT OVERHD DEPTH STATUS
  1 IRQ5       20     20       0    28    94     8    37     5     13     1 done
  2 IRQ0       30     31       1    39    55     8    11     5     13     2 done (inside #1)

 Service overhead             : 14.2% of all cycles  (avg 13.0 cycles per interrupt)
 Completion order             : IRQ0 -> IRQ5
```

---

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

1. Interrupts are checked **only between instructions**, so an instruction is never left half-finished.
2. If interrupts are enabled and the controller has an eligible request, the CPU acknowledges it (2 cycles) and reads the handler address from the vector table (2 cycles).
3. It pushes the saved words (2 cycles each), clears the interrupt-enable flag, and jumps to the handler.
4. `IRET` pops the state back (1 + 2 cycles per word) and signals End-Of-Interrupt to the controller.

**Instruction format:** `opcode (8) | rd (4) | rs (4) | immediate / address (16)`, with 32 bits per instruction.

---

## Findings

| | Minimal save | Full save |
|---|---|---|
| Words saved per interrupt | 2 (PC, FLAGS) | 10 (PC, FLAGS, R0–R7) |
| Overhead per interrupt | **13 cycles** | **45 cycles** |
| Overhead on the busy-system scenario | 28.2% | 64.9% |
| Livelock when the timer period is | ≤ 24 cycles | ≤ 56 cycles |

- **Overhead follows a simple model.** With overhead C₀ per interrupt and one interrupt every T cycles, the share of time lost is about C₀ / T. For example, at T = 100 the measured overhead is 13.1% against a predicted 13.0%.
- **Livelock.** Once the interrupt period is no longer than the total cost of one interrupt, the CPU never gets back to the main program.
- **Saving state matters.** A handler that changes a register without saving it corrupts the interrupted program in minimal mode (210 becomes 190). Full mode prevents this, at about 3.5× the overhead.

---

## Project layout

```
Source Code/
├── main.py              command-line interface
├── simulator/
│   ├── isa.py           instruction set, instruction format, cycle costs
│   ├── assembler.py     two-pass assembler (labels, .org, .vector, .word)
│   ├── pic.py           interrupt controller: IRR, IMR, ISR, priority resolver
│   ├── cpu.py           CPU, interrupt cycle, context save/restore, cycle accounting
│   ├── scenario.py      scenario loading and the integrity check
│   ├── display.py       console output
│   ├── experiments.py   overhead-versus-rate sweep
│   ├── visualize.py     charts
│   └── testcases.py     the 18 test cases
├── programs/            assembly programs and interrupt handlers
├── scenarios/           16 scenario files (device events, mode, masked lines)
├── tests/               unit tests
├── docs/                design decisions, literature notes, test derivations
└── output/              generated charts and CSV files
```

---

## Writing your own scenario

A scenario says which program to run and when each device raises its interrupt line:

```json
{
  "name": "Nested interrupts",
  "program": "../programs/demo.asm",
  "mode": "minimal",
  "masked": [],
  "events": [ { "cycle": 20, "irq": 5 }, { "cycle": 30, "irq": 0 } ],
  "periodic": [ { "irq": 0, "start": 10, "period": 100 } ]
}
```

Things to try:
- Change an event's `cycle` to move the interrupt.
- Change the timer to `"irq": 7`. It then has lower priority than the disk, so it waits instead of pre-empting.
- Add `"masked": [1]` to block the keyboard.
- Edit `programs/demo.asm` (for example `CMPI R1, 21` → `CMPI R1, 11`) to change the main program.

---

## References

- W. Stallings, *Computer Organization and Architecture: Designing for Performance*, Ch. 3
- C. Hamacher et al., *Computer Organization and Embedded Systems*, 6th ed., Ch. 3
- M. M. Mano, *Computer System Architecture*, 3rd ed., Ch. 5 and 11
- D. A. Patterson and J. L. Hennessy, *Computer Organization and Design*, Ch. 4
- Intel, *8259A Programmable Interrupt Controller* data sheet
- Arm, "A beginner's guide on interrupt latency of the Arm Cortex-M processors"
- J. C. Mogul and K. K. Ramakrishnan, "Eliminating receive livelock in an interrupt-driven kernel", *ACM TOCS* 15(3), 1997
- J. Regehr and U. Duongsaa, "Preventing interrupt overload", *LCTES* 2005
