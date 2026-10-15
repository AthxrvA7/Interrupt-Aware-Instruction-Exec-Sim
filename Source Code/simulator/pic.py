"""
pic.py - Programmable Interrupt Controller, modelled on the Intel 8259A.

The controller sits between the devices and the CPU. It keeps three 8-bit
registers, exactly like the 8259A:

    IRR  Interrupt Request Register  - which lines are asking for service
    IMR  Interrupt Mask Register     - which lines are blocked by software
    ISR  In-Service Register         - which lines are being serviced now

Priority follows the 8259A "fully nested mode": IRQ0 is the highest priority
and IRQ7 the lowest. A request is passed to the CPU only if it is not masked
and has a higher priority than every interrupt already in service. This is
what allows a higher-priority device to interrupt a lower-priority ISR but
never the other way round.
"""

from __future__ import annotations

NUM_IRQ = 8


class InterruptController:
    def __init__(self):
        self.irr = 0          # pending requests (bit n = IRQn)
        self.imr = 0          # masked lines
        self.isr = 0          # lines currently in service
        self.merged = []      # (cycle, irq) requests lost because the line was already pending

    # ---------------- device side ----------------
    def raise_irq(self, irq: int, cycle: int) -> bool:
        """A device asserts its request line. Returns False if the request
        merged with one that was already pending (the 8259A has only one IRR
        bit per line, so a second request before service is lost)."""
        if not 0 <= irq < NUM_IRQ:
            raise ValueError(f"IRQ{irq} does not exist (valid lines are 0-{NUM_IRQ - 1})")
        bit = 1 << irq
        if self.irr & bit:
            self.merged.append((cycle, irq))
            return False
        self.irr |= bit
        return True

    # ---------------- software side ----------------
    def set_mask(self, irq: int, masked: bool = True):
        if not 0 <= irq < NUM_IRQ:
            raise ValueError(f"IRQ{irq} does not exist (valid lines are 0-{NUM_IRQ - 1})")
        if masked:
            self.imr |= (1 << irq)
        else:
            self.imr &= ~(1 << irq)

    # ---------------- CPU side ----------------
    @staticmethod
    def _highest(bits: int):
        """Lowest set bit number = highest priority, or None."""
        for n in range(NUM_IRQ):
            if bits & (1 << n):
                return n
        return None

    def pending(self):
        """The IRQ the controller would present to the CPU right now, or None.
        Implements the priority resolver of the 8259A."""
        candidate = self._highest(self.irr & ~self.imr)
        if candidate is None:
            return None
        in_service = self._highest(self.isr)
        if in_service is not None and candidate >= in_service:
            return None       # not higher priority than what is being serviced
        return candidate

    def acknowledge(self) -> int:
        """CPU INTA cycle: move the winning request from IRR to ISR."""
        irq = self.pending()
        if irq is None:
            raise RuntimeError("acknowledge called with no eligible request")
        self.irr &= ~(1 << irq)
        self.isr |= (1 << irq)
        return irq

    def end_of_interrupt(self, irq: int):
        """EOI: the ISR for this line has finished."""
        self.isr &= ~(1 << irq)

    def blocked_reason(self, irq: int) -> str:
        """Explain why a pending request is waiting (used in the trace)."""
        bit = 1 << irq
        if self.imr & bit:
            return "masked in IMR"
        in_service = self._highest(self.isr)
        if in_service is not None and irq >= in_service:
            return f"IRQ{in_service} (equal/higher priority) in service"
        return ""
