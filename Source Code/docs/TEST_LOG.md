# Test Log — hand derivations and results

## Cycle-cost table used for every derivation

| Item | Cycles |
|---|---|
| MOVI, MOV, ADD, ADDI, SUB, SUBI, CMP, CMPI, EI, DI, NOP, HALT | 1 |
| JMP, JZ, JNZ, PUSH, POP, OUT | 2 |
| LOAD, STORE, CALL, RET | 3 |
| Interrupt acknowledge (hardware IRQ only) | 2 |
| Vector fetch from IVT | 2 |
| Each word pushed / popped while saving / restoring | 2 |
| IRET instruction itself | 1 |

**One interrupt costs:**
- minimal mode: entry = 2 + 2 + 2×2 = **8**, exit = 1 + 2×2 = **5**, so **13** overhead cycles
- full mode: entry = 2 + 2 + 10×2 = **24**, exit = 1 + 10×2 = **21**, so **45** overhead cycles

**ISR body lengths (from demo.asm):**
- timer = PUSH 2 + LOAD 3 + ADDI 1 + STORE 3 + POP 2 = **11**
- keyboard = PUSH 2 + LOAD 3 + OUT 2 + POP 2 = **9**
- serial = **11**
- disk = PUSH 2 + EI 1 + MOVI 1 + 8×(SUBI 1 + JNZ 2) + LOAD 3 + ADDI 1 + STORE 3 + POP 2 = **37**

**Main program (demo.asm) without interrupts:** MOVI + MOVI + EI = 3, then 20 loop passes × (ADD 1 + ADDI 1 + CMPI 1 + JNZ 2 = 5) = 100, then STORE 3 + OUT 2 + HALT 1 = 6. Total **109 cycles**, result 1+…+20 = **210**.
Loop pass *k* (k = 1…20) runs from cycle 3+5(k−1) to 3+5k. Inside a pass, instruction boundaries are at +0, +1, +2, +3 (JNZ runs from +3 to +5).

---

## Worked example: TC02, single keyboard interrupt (minimal mode), step by step

This is the case shown step by step in step mode.

| Cycle | What happens | Why |
|---|---|---|
| 28 | Pass 6 starts: ADD R0,R1 → R0 = 21 | 3 + 5×5 = 28 |
| 31–33 | JNZ executing | 2-cycle instruction |
| 32 | **Keyboard raises IRQ1** | scenario event |
| 33 | Instruction boundary: PIC has IRQ1, IE = 1, nothing in service, so **accepted**. Latency = 33 − 32 = **1** | interrupts are checked only between instructions |
| 33–35 | INTA: PIC moves IRQ1 from IRR to ISR | 2 cycles |
| 35–37 | Read IVT[1] = 0x066 (kbd_isr) | 2 cycles |
| 37–41 | Push PC (0x013) and FLAGS; SP 0x200 → 0x1FE; IE cleared | 2 words × 2 |
| 41 | First ISR instruction. Response time = 41 − 32 = **9** | |
| 41–50 | PUSH R3, LOAD R3 = 65, OUT port2 ← 65, POP R3 | body = **9** |
| 50–55 | IRET: pop FLAGS, pop PC; EOI clears IRQ1 in ISR | exit = 1 + 4 = **5** |
| 55 | Main continues at 0x013 (ADD), R0 still 21 | state restored |
| 131 | HALT finishes: 109 + 8 + 9 + 5 = **131** | |

The simulator trace shows exactly these cycle numbers (`python main.py run scenarios/02_single_interrupt.json`).

---

## Derivations for the other cases

- **TC03 (full save):** same timing to cycle 33; entry 24, body 9, exit 21, so total 109 + 54 = **163**.
- **TC04 (priority):** IRQ3 and IRQ1 both at 32 and both latched at 33. IRQ1 wins (lower number). IRQ1 runs 33 → 55 (8 + 9 + 5). At 55 IE is restored to 1 and IRQ3 is accepted at once. Latency = 55 − 32 = **23**.
- **TC05 (nested):** IRQ5 at 20 is an instruction boundary in pass 4 (18 + 2), so it is accepted at 20 and the ISR starts at 28. PUSH R5 takes 28–30. IRQ0 arrives at 30 but IE = 0. EI runs 30–31, so IRQ0 is accepted at **31** (latency **1**) and pre-empts IRQ5 (depth **2**). IRQ0 finishes at 55, then IRQ5 finishes, so the completion order is **IRQ0, IRQ5**.
- **TC06 (lower priority waits):** IRQ0 is accepted at 20 and done at 20 + 8 + 11 + 5 = 44. IRQ3 (at 24) is blocked by IE = 0 and by IRQ0 being in service. It is accepted at 44, so latency = **20** and depth stays 1.
- **TC07 (masked):** IMR bit 1 is set, so the PIC never forwards IRQ1. 0 serviced, IRQ1 still pending, **109** cycles.
- **TC08 (critical section):** MOVI 0–1, EI 1–2, NOP, NOP, DI 4–5, LOAD 5–8, ADD 8–9, 3×NOP 9–12, STORE 12–15, EI 15–16. IRQ1 at 6 can only be accepted at **16**, so latency = **10**. result = 100 + 5 = **105**.
- **TC09 (INT 8):** the service computes 12 × 12 by repeated addition, so result = **144**.
- **TC10 (unmapped):** IRQ6 is accepted at 33. Ack 2 + vector 2 = 4 cycles, IVT[6] = 0, request dropped. Total 109 + 4 = **113**, result 210.
- **TC11:** IRQ9 is outside 0–7, so the scenario is **rejected**.
- **TC12 (unsafe ISR, minimal):** the timer at 32 is accepted at 33, after 6 passes (R0 = 21, R1 = 7). The ISR sets R0 = ticks + 1 = 1. The remaining passes add 7…20 = 189, so the result is **190** (wrong, which is what this test expects to detect).
- **TC13 (same, full):** hardware restores R0 = 21, so the result is **210**.
- **TC14 (burst):** IRQ0 is accepted at 20 and its ISR starts at 28. IRQ3 requests at 22 and 25 are both latched at the next boundary (28). The second finds the IRR bit already set, so **1 lost** and rx_count = **1**.
- **TC15:** opcode 0xFF does not exist, so **fault**.
- **TC16:** endless CALL. The stack is 0x1C0–0x1FF = **64** words; the 65th push faults.
- **TC17:** `JMP finish` on **line 4**, and `finish` is never defined.
- **TC18:** the busy system in both modes must end with result 210 and identical registers.

## Results (run on 15-Oct-2026)

`python main.py test`, **18 / 18 PASS**, and `python -m unittest discover -s tests`, **34 tests OK**.

| TC | Type | Expected | Obtained | Status |
|---|---|---|---|---|
| TC01 | valid | result=210, cycles=109, serviced=0 | result=210, cycles=109, serviced=0 | PASS |
| TC02 | valid | latency=1, entry=8, body=9, exit=5, total=131 | same | PASS |
| TC03 | valid | entry=24, exit=21, total=163 | same | PASS |
| TC04 | valid | order IRQ1→IRQ3, IRQ3 latency 23 | same | PASS |
| TC05 | valid | completion IRQ0→IRQ5, depth 2, latency 1 | same | PASS |
| TC06 | valid | IRQ3 latency 20, depth 1 | same | PASS |
| TC07 | valid | serviced 0, pending [1] | same | PASS |
| TC08 | valid | latency 10, result 105 | same | PASS |
| TC09 | valid | result 144 | same | PASS |
| TC10 | invalid | unmapped 1, cycles 113 | same | PASS |
| TC11 | invalid | rejected | rejected | PASS |
| TC12 | invalid | result 190, integrity FAIL | same | PASS |
| TC13 | valid | result 210 | same | PASS |
| TC14 | valid | lost 1, rx 1 | same | PASS |
| TC15 | invalid | invalid opcode fault | same | PASS |
| TC16 | invalid | stack overflow at 64 words | same | PASS |
| TC17 | invalid | line 4 undefined label | same | PASS |
| TC18 | valid | 210 in both modes | same | PASS |

### Issue found while testing
- The first version of the busy scenario (timer every 25 cycles) did not finish in full mode, because one interrupt costs 56 cycles, more than the period. We kept this as a finding (livelock, decision D13) and changed the scenario's period to 100.
