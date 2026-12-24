# Literature Notes

What each source says that we used, and where it shows up in the project.
Online sources were opened and checked on 15-Oct-2026.

## Textbooks

**[L1] W. Stallings, *Computer Organization and Architecture: Designing for Performance*, Pearson
(Ch. 3 “A Top-Level View of Computer Function and Interconnection”).**
- The instruction cycle gains an *interrupt cycle*: after each instruction the processor checks for a
  pending interrupt; if one is pending it saves the context, loads the PC with the handler address,
  and the handler later restores the context.
- While handling one interrupt others can be disabled and stay pending (sequential handling), or
  priorities can let a higher-priority interrupt pre-empt a lower one (nested handling).
- Used in: D3 (check at instruction boundary), D6 (sequential vs nested), CPU flowchart.
- Checked via course slides of Ch. 3: https://www.ece.ucdavis.edu/~vojin/CLASSES/EEC70/W2004/presentations/Ch_03.pdf

**[L2] C. Hamacher, Z. Vranesic, S. Zaky, N. Manjikian, *Computer Organization and Embedded Systems*,
6th ed., McGraw-Hill (Ch. 3 “Basic Input/Output”).**
- Interrupt-service routine, interrupt latency, enabling/disabling interrupts, interrupt priority and
  nesting, vectored interrupts. Saving registers costs time and adds to latency.
- Used in: overhead definition (D9), minimal vs full save trade-off (D7).

**[L3] M. Morris Mano, *Computer System Architecture*, 3rd ed., Pearson (Ch. 5 & 11).**
- Interrupt cycle of the basic computer: return address saved, IEN flag cleared; priority interrupt
  by daisy chain and by a parallel priority encoder with a mask register.
- Used in: IE flag cleared on entry (D6), mask register (D4).

**[L4] D. A. Patterson, J. L. Hennessy, *Computer Organization and Design*, Morgan Kaufmann
(Ch. 4 “Exceptions”).**
- Exceptions vs interrupts, saving the address of the interrupted instruction, *precise interrupts*.
- Used in: D3, software interrupt vs hardware interrupt discussion.

## Datasheets and manuals

**[L5] Intel, *8259A Programmable Interrupt Controller* datasheet.**
https://pdos.csail.mit.edu/6.1810/2004/readings/hardware/8259A.pdf
- “The IRR is used to store all the interrupt levels which are requesting service; and the ISR is used
  to store all the interrupt levels which are being serviced.” The IMR “stores the bits which mask the
  interrupt lines to be masked.”
- Fully nested mode: “The interrupt requests are ordered in priority from 0 through 7 (0 highest).”
- EOI must be issued before returning from a service routine. Handles eight levels; cascades to 64.
- Used in: `pic.py` (D4), automatic EOI simplification (D8).

**[L6] Intel 8086 interrupt processing (Intel 8086 family user's manual; summarised in
Hacettepe University EE212 notes).**
https://www.ee.hacettepe.edu.tr/~alkar/EE212/week12[2006].pdf
- Vector table starts at 00000H: 256 entries × 4 bytes (IP, CS); vector *n* at address 4n.
- On an interrupt the CPU pushes FLAGS, CS and IP, and clears IF and TF. IRET pops IP, CS and FLAGS.
- Used in: IVT design (D5), minimal context mode (D7), IE cleared on entry (D6).

**[L7] Arm, “A beginner's guide on interrupt latency — and interrupt latency of the Arm Cortex-M
processors”.**
https://developer.arm.com/community/arm-community-blogs/b/architectures-and-processors-blog/posts/beginner-guide-on-interrupt-latency-and-interrupt-latency-of-the-arm-cortex-m-processors
- Interrupt latency = “the number of clock cycles required for a processor to respond to an interrupt
  request”, measured until the first handler instruction.
- Cortex-M3/M4: 12 cycles (zero wait state); M0: 16; M0+: 15. Hardware stacks registers automatically.
- Tail-chaining (6 cycles on M3/M4) and late arrival reduce overhead between back-to-back interrupts.
- Used in: cycle-based measurement (D9), full context mode (D7), future-work section.

## Research papers

**[L8] J. C. Mogul, K. K. Ramakrishnan, “Eliminating Receive Livelock in an Interrupt-Driven Kernel”,
*ACM Transactions on Computer Systems*, 15(3), 1997 (first presented at USENIX 1996).**
https://pdos.csail.mit.edu/6.828/2019/readings/mogul96usenix.pdf
- At high interrupt rates the system spends all its time servicing interrupts and makes no useful
  progress (“receive livelock”).
- Used in: D13 and the overhead-vs-rate experiment, where livelock appears below a timer period of
  24 cycles (minimal) / 56 cycles (full).

**[L9] J. Regehr, U. Duongsaa, “Preventing Interrupt Overload”, *Proc. ACM LCTES*, 2005.**
https://users.cs.utah.edu/~regehr/papers/lctes05/
- Embedded systems can be overloaded by unexpectedly frequent interrupts; proposes limiting the
  interrupt rate in hardware or software.
- Used in: limitations / future work (rate limiting).

## How these map to the project

| Topic phrase | Concept | Sources |
|---|---|---|
| Execute a program | fetch–decode–execute cycle | L1, L4 |
| Accept prioritized interrupts | IRR/IMR/ISR, fixed priority, nesting | L1, L3, L5 |
| Save and restore CPU state | push PC/FLAGS (+regs), IRET | L2, L6, L7 |
| Access an interrupt vector table | vector *n* → ISR address | L5, L6 |
| Measure service overhead | latency, cycles per interrupt, livelock | L2, L7, L8, L9 |
