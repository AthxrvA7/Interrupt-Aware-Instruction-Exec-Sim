"""
Unit tests for the simulator.  Run from the project folder with either:

    python -m unittest discover -s tests -v
    python -m pytest tests            (if pytest is installed)
"""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from simulator.isa import Instruction, decode, OPCODES                  # noqa: E402
from simulator.assembler import assemble, assemble_file, AssemblerError               # noqa: E402
from simulator.pic import InterruptController                          # noqa: E402
from simulator.cpu import CPU                                           # noqa: E402
from simulator.testcases import CASES, check                            # noqa: E402
from simulator.experiments import run_with_timer                       # noqa: E402


class TestInstructionFormat(unittest.TestCase):
    def test_encode_decode_roundtrip(self):
        for name in OPCODES:
            ins = Instruction(name, rd=3, rs=5, imm=0x1A4)
            back = decode(ins.encode())
            self.assertEqual((back.name, back.rd, back.rs, back.imm), (name, 3, 5, 0x1A4))

    def test_field_layout(self):
        word = Instruction("ADD", rd=1, rs=2).encode()
        self.assertEqual(word, 0x06120000)       # opcode 06 | rd 1 | rs 2 | imm 0000

    def test_invalid_opcode(self):
        with self.assertRaises(ValueError):
            decode(0xFF000000)


class TestAssembler(unittest.TestCase):
    def test_labels_and_vectors(self):
        p = assemble(".vector 2, isr\n.org 0x10\nstart: NOP\n HALT\n.org 0x40\nisr: IRET\n")
        self.assertEqual(p.symbols["isr"], 0x40)
        self.assertEqual(p.memory[2], 0x40)          # IVT[2] holds the ISR address
        self.assertEqual(p.entry, 0x10)

    def test_errors_report_line_numbers(self):
        bad = {
            "start: FOO R1\n": "unknown instruction",
            "start: ADD R1\n": "expects 2 operand",
            "start: MOV R9, R1\n": "not a register",
            "a: NOP\na: NOP\n": "defined twice",
            ".vector 20, a\na: NOP\n": "outside IVT",
        }
        for src, msg in bad.items():
            with self.assertRaises(AssemblerError) as ctx:
                assemble(src)
            self.assertIn(msg, str(ctx.exception))
            self.assertIn("line", str(ctx.exception))


class TestInterruptController(unittest.TestCase):
    def test_fixed_priority(self):
        pic = InterruptController()
        pic.raise_irq(5, 0)
        pic.raise_irq(2, 0)
        self.assertEqual(pic.pending(), 2)          # lower number = higher priority

    def test_fully_nested_mode(self):
        pic = InterruptController()
        pic.raise_irq(3, 0)
        self.assertEqual(pic.acknowledge(), 3)      # IRQ3 now in service
        pic.raise_irq(5, 1)
        self.assertIsNone(pic.pending())            # lower priority must wait
        pic.raise_irq(1, 2)
        self.assertEqual(pic.pending(), 1)          # higher priority may nest
        pic.end_of_interrupt(3)
        pic.acknowledge()
        pic.end_of_interrupt(1)
        self.assertEqual(pic.pending(), 5)          # now IRQ5 can go

    def test_mask(self):
        pic = InterruptController()
        pic.set_mask(4)
        pic.raise_irq(4, 0)
        self.assertIsNone(pic.pending())
        pic.set_mask(4, False)
        self.assertEqual(pic.pending(), 4)

    def test_invalid_line(self):
        with self.assertRaises(ValueError):
            InterruptController().raise_irq(8, 0)


class TestCPU(unittest.TestCase):
    def test_flags_and_arithmetic(self):
        p = assemble("start: MOVI R0, 5\n SUBI R0, 5\n HALT\n")
        cpu = CPU(p).run()
        self.assertEqual(cpu.regs[0], 0)
        self.assertEqual(cpu.flags_text(), "---Z")

    def test_ie_cleared_on_entry_and_restored_by_iret(self):
        src = (".vector 0, isr\nstart: EI\n NOP\n NOP\n NOP\n HALT\n"
               "isr: MOVI R7, 1\n IRET\n")
        cpu = CPU(assemble(src), mode="minimal")
        cpu.schedule(1, 0)
        cpu.step()                       # EI
        cpu.step()                       # interrupt entry
        self.assertFalse(cpu.ie)         # hardware cleared IE
        cpu.run()
        self.assertTrue(cpu.ie)          # IRET restored the saved FLAGS
        self.assertEqual(cpu.sp, 0x200)  # stack balanced

    def test_cycle_accounting_adds_up(self):
        cpu = CPU(assemble_file(os.path.join(ROOT, "programs", "demo.asm")), mode="full")
        cpu.schedule_periodic(0, 10, 40)
        cpu.schedule(30, 5)
        cpu.run()
        self.assertEqual(sum(cpu.buckets.values()), cpu.cycle)
        self.assertEqual(sum(e - s for s, e, _, _ in cpu.timeline), cpu.cycle)

    def test_iret_outside_isr_is_a_fault(self):
        cpu = CPU(assemble("start: IRET\n")).run()
        self.assertIn("IRET executed outside", cpu.fault)

    def test_invalid_mode(self):
        with self.assertRaises(ValueError):
            CPU(assemble("start: HALT\n"), mode="partial")


class TestOverheadModel(unittest.TestCase):
    """Measured overhead must match the analytical model:
       overhead fraction ~= (cycles per interrupt) / (timer period)."""

    def test_overhead_matches_formula(self):
        for mode, per_int in (("minimal", 13), ("full", 45)):
            r = run_with_timer(100, mode)
            self.assertAlmostEqual(r["overhead_pct"], 100 * per_int / 100, delta=1.0)

    def test_livelock_threshold(self):
        # one timer interrupt costs 24 cycles (minimal) / 56 cycles (full)
        self.assertFalse(run_with_timer(20, "minimal")["finished"])
        self.assertTrue(run_with_timer(30, "minimal")["finished"])
        self.assertFalse(run_with_timer(50, "full")["finished"])
        self.assertTrue(run_with_timer(60, "full")["finished"])


class TestFormalCases(unittest.TestCase):
    """The TC01-TC18 table used in the report."""


def _make(case):
    def test(self):
        outcome = check(case)
        self.assertTrue(outcome.passed, f"{case.tc}: expected {case.expected} | obtained {outcome.obtained}")
    return test


for _case in CASES:
    setattr(TestFormalCases, f"test_{_case.tc}", _make(_case))


if __name__ == "__main__":
    unittest.main(verbosity=2)
