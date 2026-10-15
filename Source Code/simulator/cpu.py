"""
cpu.py - The interrupt-aware CPU.

Instruction cycle (Stallings, Ch. 3 "Instruction cycle with interrupts"):

    +--> [ check interrupt ] --(IE=1 and PIC has an eligible request)--> interrupt cycle
    |            |  no                                                     (ack, vector,
    |            v                                                          save context)
    |     [ fetch ] -> [ decode ] -> [ execute ]                                |
    +-----------------------------------------------<---------------------------+

Interrupts are only checked BETWEEN instructions, so an instruction is never
left half done ("precise interrupts").

Interrupt cycle performed by the hardware:
    1. acknowledge      PIC moves the request from IRR to ISR     (CYCLES_ACK)
    2. vector fetch     ISR address = memory[IVT_BASE + vector]   (CYCLES_VECTOR)
    3. save context     push PC, FLAGS (+ R0-R7 in "full" mode)   (CYCLES_PER_PUSH each)
    4. clear IE         no further maskable interrupts until the ISR runs EI
    5. jump             PC = ISR address
IRET reverses step 3 and sends End-Of-Interrupt to the PIC.

Every clock cycle is charged to exactly one bucket - main program, ISR body,
interrupt entry overhead or interrupt exit overhead - so the service overhead
can be measured exactly.
"""

from __future__ import annotations
from dataclasses import dataclass, field

from .isa import (NUM_REGS, WORD_MASK, MEM_SIZE, IVT_BASE, IVT_SIZE, STACK_LIMIT,
                  STACK_TOP, FLAG_Z, FLAG_N, FLAG_C, FLAG_IE, OPCODES, decode,
                  CYCLES_ACK, CYCLES_VECTOR, CYCLES_PER_PUSH, CYCLES_PER_POP)
from .pic import InterruptController, NUM_IRQ

CONTEXT_MODES = ("minimal", "full")


class CPUFault(Exception):
    """Unrecoverable error inside the simulated machine (bad opcode, stack overflow...)."""


@dataclass
class InterruptRecord:
    """Everything measured about one interrupt, from request to return."""
    seq: int                       # 1, 2, 3 ... in order of acceptance
    source: str                    # "IRQ" (hardware) or "INT" (software)
    line: int                      # IRQ number or software vector number
    vector: int                    # IVT index used
    raised: int                    # cycle the request was made
    accepted: int = -1             # cycle the CPU started the interrupt cycle
    isr_start: int = -1            # cycle the first ISR instruction started
    done: int = -1                 # cycle IRET finished
    isr_address: int = 0
    entry_cycles: int = 0          # ack + vector + save
    exit_cycles: int = 0           # IRET + restore
    body_cycles: int = 0           # ISR instructions (excluding nested ISRs)
    depth: int = 1                 # nesting level (1 = interrupted the main program)
    parent: int | None = None      # seq of the interrupt it pre-empted
    status: str = "active"         # active / done / unmapped

    @property
    def name(self) -> str:
        return f"IRQ{self.line}" if self.source == "IRQ" else f"INT{self.line}"

    @property
    def latency(self) -> int:
        """Cycles from request until the CPU starts responding."""
        return self.accepted - self.raised

    @property
    def response(self) -> int:
        """Cycles from request until the first ISR instruction."""
        return self.isr_start - self.raised if self.isr_start >= 0 else -1

    @property
    def overhead(self) -> int:
        return self.entry_cycles + self.exit_cycles


@dataclass
class TraceEntry:
    cycle: int          # cycle at which this step started
    cycles: int         # how many cycles it took
    kind: str           # EXEC, IRQ, ACCEPT, SAVE, VECTOR, RESTORE, OUT, MERGED, UNMAPPED, FAULT, HALT
    pc: int
    text: str
    detail: str = ""
    depth: int = 0      # nesting depth when it happened (0 = main program)


class CPU:
    def __init__(self, program, mode: str = "full", masked=(), max_cycles: int = 20000):
        if mode not in CONTEXT_MODES:
            raise ValueError(f"context mode must be one of {CONTEXT_MODES}")
        self.mode = mode
        self.program = program
        self.mem = list(program.memory)
        self.regs = [0] * NUM_REGS
        self.pc = program.entry
        self.sp = STACK_TOP
        self.flags = 0                     # IE starts at 0: program must execute EI
        self.cycle = 0
        self.max_cycles = max_cycles
        self.halted = False
        self.stop_reason = ""
        self.fault = None

        self.pic = InterruptController()
        for irq in masked:
            self.pic.set_mask(irq, True)

        self.events = []                   # sorted list of (cycle, irq) device requests
        self.raised_at = {}                # irq -> cycle its current request was made
        self.frames = []                   # stack of active InterruptRecords (nesting)
        self.records = []                  # every interrupt accepted, in order
        self.trace = []
        self.outputs = []                  # (cycle, port, value) written by OUT
        self.min_sp = self.sp              # deepest stack use

        # cycle accounting
        self.buckets = {"main": 0, "isr": 0, "entry": 0, "exit": 0}
        self.timeline = []                 # [start, end, bucket, label]

    # ================================================================== setup
    def schedule(self, cycle: int, irq: int):
        """A device will raise IRQ `irq` at clock cycle `cycle`."""
        if not 0 <= irq < NUM_IRQ:
            raise ValueError(f"IRQ{irq} does not exist (valid lines are 0-{NUM_IRQ - 1})")
        if cycle < 0:
            raise ValueError("event cycle cannot be negative")
        self.events.append((cycle, irq))
        self.events.sort()

    def schedule_periodic(self, irq: int, start: int, period: int, until: int | None = None):
        """A timer-like device raising `irq` every `period` cycles."""
        if period <= 0:
            raise ValueError("period must be positive")
        until = self.max_cycles if until is None else until
        for c in range(start, until, period):
            self.schedule(c, irq)

    # ================================================================ helpers
    def _log(self, kind, text, detail="", cycles=0, pc=None, at=None):
        self.trace.append(TraceEntry(self.cycle if at is None else at, cycles, kind,
                                     self.pc if pc is None else pc, text, detail,
                                     len(self.frames)))

    def _charge(self, n: int, bucket: str, record: InterruptRecord | None = None):
        """Advance the clock by n cycles and book them to one bucket."""
        if n <= 0:
            return
        if bucket in ("main", "isr"):
            bucket = "isr" if self.frames else "main"
            record = self.frames[-1] if self.frames else None
        label = record.name if record else "main"
        if bucket == "isr":
            record.body_cycles += n
        elif bucket == "entry":
            record.entry_cycles += n
        elif bucket == "exit":
            record.exit_cycles += n
        self.buckets[bucket] += n
        start = self.cycle
        self.cycle += n
        last = self.timeline[-1] if self.timeline else None
        if last and last[1] == start and last[2] == bucket and last[3] == label:
            last[1] = self.cycle
        else:
            self.timeline.append([start, self.cycle, bucket, label])

    def _push(self, value: int):
        if self.sp - 1 < STACK_LIMIT:
            raise CPUFault(f"stack overflow (SP would go below 0x{STACK_LIMIT:03X})")
        self.sp -= 1
        self.mem[self.sp] = value & 0xFFFFFFFF
        self.min_sp = min(self.min_sp, self.sp)

    def _pop(self) -> int:
        if self.sp >= STACK_TOP:
            raise CPUFault("stack underflow (POP with empty stack)")
        value = self.mem[self.sp]
        self.sp += 1
        return value

    def _check_addr(self, addr: int):
        if not 0 <= addr < MEM_SIZE:
            raise CPUFault(f"memory address 0x{addr:X} out of range")

    def _set_flags(self, result: int, carry: bool):
        f = self.flags & FLAG_IE                     # keep IE, recompute the rest
        if result & WORD_MASK == 0:
            f |= FLAG_Z
        if result & 0x8000:
            f |= FLAG_N
        if carry:
            f |= FLAG_C
        self.flags = f

    @property
    def ie(self) -> bool:
        return bool(self.flags & FLAG_IE)

    def flags_text(self) -> str:
        return "".join(ch if self.flags & bit else "-"
                       for ch, bit in (("I", FLAG_IE), ("C", FLAG_C), ("N", FLAG_N), ("Z", FLAG_Z)))

    # ======================================================= device requests
    def _deliver_events(self):
        """Latch every device request whose time has come into the PIC."""
        while self.events and self.events[0][0] <= self.cycle:
            when, irq = self.events.pop(0)
            if self.pic.raise_irq(irq, when):
                self.raised_at[irq] = when
                why = []
                if not self.ie:
                    why.append("IE=0")
                reason = self.pic.blocked_reason(irq)
                if reason:
                    why.append(reason)
                note = "will wait: " + ", ".join(why) if why else "eligible"
                self._log("IRQ", f"IRQ{irq} requested (at cycle {when})", note)
            else:
                self._log("MERGED", f"IRQ{irq} requested again (at cycle {when})",
                          "already pending -> request lost (one IRR bit per line)")

    # ===================================================== interrupt cycle
    def _enter_interrupt(self, source: str, line: int, vector: int, raised: int):
        """Hardware interrupt cycle: acknowledge, vector, save context, jump."""
        rec = InterruptRecord(seq=len(self.records) + 1, source=source, line=line,
                              vector=vector, raised=raised, accepted=self.cycle,
                              depth=len(self.frames) + 1,
                              parent=self.frames[-1].seq if self.frames else None)
        self.records.append(rec)
        interrupted = "main program" if not self.frames else self.frames[-1].name
        self._log("ACCEPT", f"{rec.name} accepted, interrupting {interrupted}",
                  f"waited {rec.latency} cycle(s); PIC: IRR->ISR (INTA)" if source == "IRQ"
                  else "software interrupt", CYCLES_ACK if source == "IRQ" else 0)

        if source == "IRQ":
            self._charge(CYCLES_ACK, "entry", rec)          # INTA bus cycles

        # read the Interrupt Vector Table
        vec_start = self.cycle
        isr_addr = self.mem[IVT_BASE + vector] & WORD_MASK
        self._charge(CYCLES_VECTOR, "entry", rec)
        rec.isr_address = isr_addr
        if isr_addr == 0:
            rec.status = "unmapped"
            rec.done = self.cycle
            if source == "IRQ":
                self.pic.end_of_interrupt(line)
            self._log("UNMAPPED", f"IVT[{vector}] is empty", "no ISR installed -> request ignored",
                      CYCLES_VECTOR, at=vec_start)
            return
        self._log("VECTOR", f"IVT[{vector}] -> ISR at 0x{isr_addr:03X}",
                  f"read from address 0x{IVT_BASE + vector:03X}", CYCLES_VECTOR, at=vec_start)

        # save the CPU state on the stack
        saved = [("PC", self.pc), ("FLAGS", self.flags)]
        if self.mode == "full":
            saved += [(f"R{i}", self.regs[i]) for i in range(NUM_REGS)]
        start = self.cycle
        for _, value in saved:
            self._push(value)
            self._charge(CYCLES_PER_PUSH, "entry", rec)
        names = ", ".join(n for n, _ in saved)
        self._log("SAVE", f"context saved ({len(saved)} words)",
                  f"{names} -> stack, SP=0x{self.sp:03X}", self.cycle - start, at=start)

        self.flags &= ~FLAG_IE                              # mask further interrupts
        self.frames.append(rec)
        self.pc = isr_addr
        rec.isr_start = self.cycle

    def _return_from_interrupt(self):
        """IRET: restore the saved context and signal End-Of-Interrupt."""
        if not self.frames:
            raise CPUFault("IRET executed outside an interrupt service routine")
        rec = self.frames[-1]
        iret_pc = self.pc - 1
        start = self.cycle
        self._charge(OPCODES["IRET"][2], "exit", rec)
        count = NUM_REGS + 2 if self.mode == "full" else 2
        if self.mode == "full":
            for i in reversed(range(NUM_REGS)):
                self.regs[i] = self._pop() & WORD_MASK
                self._charge(CYCLES_PER_POP, "exit", rec)
        self.flags = self._pop() & 0xF
        self._charge(CYCLES_PER_POP, "exit", rec)
        self.pc = self._pop() & WORD_MASK
        self._charge(CYCLES_PER_POP, "exit", rec)
        self.frames.pop()
        if rec.source == "IRQ":
            self.pic.end_of_interrupt(rec.line)
        rec.done = self.cycle
        rec.status = "done"
        back_to = "main program" if not self.frames else self.frames[-1].name
        self._log("RESTORE", f"IRET: {rec.name} done, {count} words restored",
                  f"EOI sent, back to {back_to} at 0x{self.pc:03X}",
                  self.cycle - start, pc=iret_pc, at=start)

    # ============================================================ main loop
    def step(self) -> bool:
        """Run one instruction OR one interrupt entry. Returns False when stopped."""
        if self.halted:
            return False
        try:
            if self.cycle >= self.max_cycles:
                self.halted = True
                self.stop_reason = f"cycle limit ({self.max_cycles}) reached"
                return False
            self._deliver_events()

            # --- interrupt check at the instruction boundary ---
            if self.ie:
                irq = self.pic.pending()
                if irq is not None:
                    self.pic.acknowledge()
                    self._enter_interrupt("IRQ", irq, irq, self.raised_at.pop(irq, self.cycle))
                    return True

            self._execute_one()
        except CPUFault as e:
            self.halted = True
            self.fault = str(e)
            self.stop_reason = "CPU fault: " + str(e)
            self._log("FAULT", "CPU FAULT", str(e))
            return False
        return not self.halted

    def run(self):
        while self.step():
            pass
        return self

    # ============================================================ execute
    def _execute_one(self):
        self._check_addr(self.pc)
        word = self.mem[self.pc]
        try:
            ins = decode(word)
        except ValueError as e:
            raise CPUFault(f"{e} at address 0x{self.pc:03X}") from None
        pc = self.pc
        self.pc += 1
        name, rd, rs, imm = ins.name, ins.rd, ins.rs, ins.imm
        cost = OPCODES[name][2]
        before = list(self.regs)
        detail = ""

        if name == "IRET":                 # handled separately (its cost is exit overhead)
            self._return_from_interrupt()
            return
        if name == "INT":                  # software interrupt through the IVT
            if not 0 <= imm < IVT_SIZE:
                raise CPUFault(f"INT {imm}: vector outside IVT (0-{IVT_SIZE - 1})")
            self._charge(cost, "main")
            self.trace.append(TraceEntry(self.cycle - cost, cost, "EXEC", pc, ins.text(),
                                         "software interrupt", len(self.frames)))
            self._enter_interrupt("INT", imm, imm, self.cycle)
            return

        if name == "NOP":
            pass
        elif name == "HALT":
            self.halted = True
            self.stop_reason = "HALT executed"
        elif name == "MOVI":
            self.regs[rd] = imm & WORD_MASK
        elif name == "MOV":
            self.regs[rd] = self.regs[rs]
        elif name == "LOAD":
            self._check_addr(imm)
            self.regs[rd] = self.mem[imm] & WORD_MASK
        elif name == "STORE":
            self._check_addr(imm)
            self.mem[imm] = self.regs[rd]
            detail = f"mem[0x{imm:03X}]={self.regs[rd]}"
        elif name in ("ADD", "ADDI"):
            b = self.regs[rs] if name == "ADD" else imm
            r = self.regs[rd] + b
            self._set_flags(r, r > WORD_MASK)
            self.regs[rd] = r & WORD_MASK
        elif name in ("SUB", "SUBI", "CMP", "CMPI"):
            b = self.regs[rs] if name in ("SUB", "CMP") else imm
            r = self.regs[rd] - b
            self._set_flags(r, self.regs[rd] < b)
            if name in ("SUB", "SUBI"):
                self.regs[rd] = r & WORD_MASK
        elif name == "JMP":
            self.pc = imm
        elif name == "JZ":
            if self.flags & FLAG_Z:
                self.pc = imm
        elif name == "JNZ":
            if not self.flags & FLAG_Z:
                self.pc = imm
        elif name == "CALL":
            self._push(self.pc)
            self.pc = imm
        elif name == "RET":
            self.pc = self._pop() & WORD_MASK
        elif name == "PUSH":
            self._push(self.regs[rd])
            detail = f"SP=0x{self.sp:03X}"
        elif name == "POP":
            self.regs[rd] = self._pop() & WORD_MASK
        elif name == "EI":
            self.flags |= FLAG_IE
            detail = "interrupts enabled"
        elif name == "DI":
            self.flags &= ~FLAG_IE
            detail = "interrupts disabled"
        elif name == "OUT":
            self.outputs.append((self.cycle, imm, self.regs[rd]))
            detail = f"port {imm} <- {self.regs[rd]}"

        self._charge(cost, "main")
        changed = [f"R{i}={self.regs[i]}" for i in range(NUM_REGS) if self.regs[i] != before[i]]
        detail = ", ".join(changed + ([detail] if detail else []))
        self.trace.append(TraceEntry(self.cycle - cost, cost,
                                     "HALT" if name == "HALT" else "EXEC",
                                     pc, ins.text(), detail, len(self.frames)))

    # ============================================================ results
    def summary(self) -> dict:
        served = [r for r in self.records if r.status == "done"]
        total = self.cycle
        overhead = self.buckets["entry"] + self.buckets["exit"]
        lat = [r.latency for r in served]
        resp = [r.response for r in served]
        return {
            "mode": self.mode,
            "stop_reason": self.stop_reason,
            "total_cycles": total,
            "main_cycles": self.buckets["main"],
            "isr_cycles": self.buckets["isr"],
            "entry_cycles": self.buckets["entry"],
            "exit_cycles": self.buckets["exit"],
            "overhead_cycles": overhead,
            "overhead_pct": 100.0 * overhead / total if total else 0.0,
            "interrupt_load_pct": 100.0 * (overhead + self.buckets["isr"]) / total if total else 0.0,
            "serviced": len(served),
            "unmapped": sum(1 for r in self.records if r.status == "unmapped"),
            "merged_lost": len(self.pic.merged),
            "still_pending": [n for n in range(NUM_IRQ) if self.pic.irr & (1 << n)],
            "avg_latency": sum(lat) / len(lat) if lat else 0.0,
            "max_latency": max(lat) if lat else 0,
            "avg_response": sum(resp) / len(resp) if resp else 0.0,
            "avg_overhead_per_int": overhead / len(served) if served else 0.0,
            "max_nesting": max((r.depth for r in self.records), default=0),
            "max_stack_words": STACK_TOP - self.min_sp,
            "service_order": [r.name for r in served],
            "completion_order": [r.name for r in sorted(served, key=lambda r: r.done)],
        }
