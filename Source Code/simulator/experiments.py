"""
experiments.py - Overhead experiments used in the report.

sweep_timer(): run the workload program (sum 1..300) with a periodic timer interrupt (IRQ0)
at many different periods, in both context-save modes, and record how much
of the CPU time is lost to interrupt overhead and how long the main program
takes to finish. When interrupts arrive faster than they can be serviced the
main program never finishes - this is "interrupt livelock" (Mogul &
Ramakrishnan, 1997).
"""

from __future__ import annotations
import os

from .assembler import assemble_file
from .cpu import CPU, CONTEXT_MODES

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(ROOT, "programs", "demo.asm")
WORKLOAD = os.path.join(ROOT, "programs", "workload.asm")
WORKLOAD_RESULT = 45150          # 1 + 2 + ... + 300
WORKLOAD_CYCLES = 1509           # 3 + 300 x 5 + 6 cycles with no interrupts


def run_with_timer(period: int, mode: str, max_cycles: int = 60000, program=None):
    program = program or assemble_file(WORKLOAD)
    cpu = CPU(program, mode=mode, max_cycles=max_cycles)
    cpu.schedule_periodic(0, start=10, period=period)
    cpu.run()
    s = cpu.summary()
    finished = s["stop_reason"] == "HALT executed"
    return {
        "period": period,
        "mode": mode,
        "finished": finished,
        "total_cycles": s["total_cycles"] if finished else None,
        "overhead_pct": s["overhead_pct"],
        "load_pct": s["interrupt_load_pct"],
        "serviced": s["serviced"],
        "lost": s["merged_lost"],
        "result_ok": finished and cpu.mem[program.symbols["result"]] == WORKLOAD_RESULT,
    }


def sweep_timer(periods=None):
    periods = periods or list(range(20, 301, 10))
    program = assemble_file(WORKLOAD)
    rows = []
    for mode in CONTEXT_MODES:
        for p in periods:
            rows.append(run_with_timer(p, mode, program=program))
    return rows


def single_interrupt_cost():
    """Cycle cost of ONE timer interrupt in each mode, split into its phases."""
    from .isa import CYCLES_ACK, CYCLES_VECTOR
    out = {}
    program = assemble_file(DEMO)
    for mode in CONTEXT_MODES:
        cpu = CPU(program, mode=mode)
        cpu.schedule(20, 0)
        cpu.run()
        r = cpu.records[0]
        out[mode] = {
            "Acknowledge": CYCLES_ACK,
            "Vector fetch": CYCLES_VECTOR,
            "Save context": r.entry_cycles - CYCLES_ACK - CYCLES_VECTOR,
            "ISR body": r.body_cycles,
            "IRET + restore": r.exit_cycles,
        }
    return out
