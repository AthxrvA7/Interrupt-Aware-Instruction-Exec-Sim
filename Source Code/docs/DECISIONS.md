# Decision Log — Interrupt-Aware Instruction Execution Simulator

Each entry records **what** we decided, **why**, and **what we gave up**. Sources are listed in
[LITERATURE.md](LITERATURE.md) as [L1], [L2], …

| # | Date | Decision |
|---|------|----------|
| D1 | 15-Oct-2026 | Python 3 with only the standard library for the simulator; matplotlib only for charts |
| D2 | 15-Oct-2026 | Our own small 24-instruction ISA with a fixed 32-bit instruction format |
| D3 | 15-Oct-2026 | Check for interrupts only between instructions |
| D4 | 15-Oct-2026 | Interrupt controller modelled on the Intel 8259A (IRR / IMR / ISR, fully nested priority) |
| D5 | 15-Oct-2026 | 16-entry Interrupt Vector Table at address 0, one word per entry |
| D6 | 15-Oct-2026 | Hardware clears IE on entry; nesting only if the ISR executes EI |
| D7 | 15-Oct-2026 | Two context-save modes: *minimal* (PC+FLAGS) and *full* (PC+FLAGS+R0–R7) |
| D8 | 15-Oct-2026 | Automatic End-Of-Interrupt when IRET executes |
| D9 | 15-Oct-2026 | Measure overhead in simulated clock cycles, not wall-clock time |
| D10 | 15-Oct-2026 | Verify correctness by comparing with an interrupt-free run |
| D11 | 15-Oct-2026 | Error policy: unmapped vector is ignored; bad opcode, stack overflow, IRET outside ISR are faults |
| D12 | 15-Oct-2026 | Expected test results worked out by hand first, then compared with the simulator |
| D13 | 15-Oct-2026 | Separate longer workload program for the overhead-vs-rate experiment |

---

### D1 — Language: Python 3, standard library only
- **Why:** The guidelines value a *correct, well-tested basic implementation* over extra features.
  Python lets us keep every module short and readable, which matters because each of us must explain
  and modify the code in the viva. No install step means it runs on any lab PC (`python main.py ...`).
- **Alternatives:** C (closer to hardware but much more code for parsing, output and charts);
  Logisim / Verilog (good for circuits but very hard to measure overhead or show a trace).
- **Trade-off:** Python is slow, but our programs are only a few thousand cycles long, so it does not matter.

### D2 — Custom ISA, fixed 32-bit format `opcode(8) | rd(4) | rs(4) | imm(16)`
- **Why:** Emulating a real CPU (8086, ARM) would bury the interrupt mechanism under unrelated detail.
  A small RISC-like set (MOV, LOAD/STORE, ADD/SUB/CMP, jumps, CALL/RET, PUSH/POP, EI/DI, INT, IRET, OUT)
  is enough to write a real main program and real ISRs. A fixed length means PC always advances by one
  word, so the saved return address is simple to explain.
- **Cycle costs** follow the textbook idea that register ops are cheap and memory/stack/branch ops cost
  more [L1, L2]: 1 cycle ALU, 2 cycles branch/stack/OUT, 3 cycles LOAD/STORE/CALL/RET.
- **Trade-off:** Absolute cycle numbers are not those of any real chip; the *relative* comparisons
  (minimal vs full save, overhead vs rate) are what we analyse.

### D3 — Interrupts checked at the instruction boundary
- **Why:** This is the standard “instruction cycle with interrupts” [L1]: fetch → execute → check for
  interrupt. It gives *precise interrupts* [L4] — an instruction is never half done, so saving PC and
  FLAGS is enough to resume. It also explains why latency is non-zero: a request that arrives during a
  2-cycle JNZ waits for it to finish (TC02 shows a latency of 1 cycle).

### D4 — 8259A-style controller (IRR, IMR, ISR; IRQ0 highest)
- **Why:** The 8259A datasheet [L5] defines exactly the three registers our topic needs: requests
  waiting (IRR), requests masked by software (IMR), interrupts being serviced (ISR). Its *fully nested
  mode* gives a clear priority rule: a request is forwarded only if it beats everything in service.
- **Faithful details kept:** one IRR bit per line, so a second request before service is **lost**
  (TC14); masking per line (TC07).
- **Simplified:** no cascading, no rotating priority, no edge/level trigger options.

### D5 — Interrupt Vector Table: 16 entries at 0x000–0x00F
- **Why:** Same idea as the 8086 IVT at address 0 [L6], where vector *n* is found at a fixed address.
  We use one word per entry (the ISR address) instead of the 8086's 4-byte CS:IP pair because our
  memory is word-addressed and not segmented.
- **Layout:** vectors 0–7 = hardware IRQ0–IRQ7, vectors 8–15 = software `INT n`.
- An entry containing 0 means “no ISR installed” (see D11).

### D6 — IE cleared on entry; nesting is opt-in
- **Why:** Matches the 8086, which clears IF on entry so the ISR starts with interrupts off [L6].
  An ISR that wants to be pre-empted executes `EI`; the PIC still only lets **higher** priorities in.
  This gives both behaviours from [L1]: *sequential* handling (timer ISR, IE stays 0, TC06) and
  *nested* handling (disk ISR runs EI, TC05).
- IRET restores the saved FLAGS, so IE automatically returns to its value before the interrupt.

### D7 — Two context-save modes
- **minimal:** hardware pushes PC and FLAGS (like the 8086 [L6]); the ISR must save any register it uses.
- **full:** hardware also pushes R0–R7 (in the spirit of Cortex-M automatic stacking of R0–R3, R12,
  LR, PC, xPSR [L7]).
- **Why both:** This is the central trade-off of *saving and restoring CPU state*: full save is always
  safe (TC13) but costs 45 cycles of overhead per interrupt instead of 13; minimal is fast but an ISR
  that forgets to save a register corrupts the main program (TC12).

### D8 — Automatic End-Of-Interrupt on IRET
- **Why:** On a real 8259A the ISR must send an EOI command before IRET [L5]. Forgetting it is a common
  bug but is not the focus of our topic. Pairing EOI with IRET keeps ISRs short. Recorded as a
  simplification in the report's limitations.

### D9 — Overhead measured in simulated clock cycles
- **Why:** Wall-clock time of a Python program measures Python, not the simulated CPU, and changes
  from run to run. A cycle counter is exact and repeatable, and is how interrupt latency is specified
  for real processors [L7].
- **Every cycle is charged to exactly one bucket:** main program, ISR body, entry overhead
  (acknowledge + vector fetch + save) or exit overhead (IRET + restore). A unit test checks the
  buckets add up to the total.
- **Metrics:** latency (request → CPU starts responding), response time (request → first ISR
  instruction), overhead per interrupt, overhead % of all cycles, total interrupt load %.

### D10 — Correctness by comparison with an interrupt-free run
- **Why:** Interrupts must be *invisible* to the interrupted program. So each run is repeated with no
  device events, and the final registers and `result` word must be identical. This turns
  “save and restore CPU state” into a pass/fail check.

### D11 — Error-handling policy
| Situation | Behaviour | Reason |
|---|---|---|
| IVT entry is 0 | ack + vector cycles charged, request dropped, EOI sent, program continues | a stray device must not crash the system |
| IRQ number outside 0–7 | scenario rejected with a clear message | there is no such hardware line |
| Invalid opcode | CPU fault, simulation stops | the CPU cannot know what to do |
| Stack overflow (below 0x1C0) / underflow | CPU fault | protects code and data memory |
| IRET outside an ISR | CPU fault | no saved context to restore |
| Assembler mistakes | error with line number | helps the user fix the program |

### D12 — Expected results computed by hand first
- **Why:** If expected values came from the simulator itself, the tests would only prove that the
  simulator agrees with itself. All 18 expected values were derived from the cycle-cost table
  (see [TEST_LOG.md](TEST_LOG.md)); the first full run matched 17 of 18 (see D13 for the 18th).

### D13 — Separate workload for the overhead experiment
- **Observation:** The first version of the busy-system scenario used a 25-cycle timer. In full mode a
  timer interrupt costs 56 cycles, so the main program never finished: **interrupt livelock** [L8].
- **Decision:** (a) busy-system demo uses a 100-cycle timer; (b) livelock is studied on purpose in the
  sweep experiment; (c) the sweep uses `workload.asm` (sum 1..300, 1509 cycles) because the 109-cycle
  demo program gave step-shaped curves (too few interrupts to average).
- **Result:** measured overhead ≈ (overhead cycles per interrupt) ÷ (timer period), and livelock starts
  exactly when the period drops below the full cost of one interrupt (24 cycles minimal, 56 full).
