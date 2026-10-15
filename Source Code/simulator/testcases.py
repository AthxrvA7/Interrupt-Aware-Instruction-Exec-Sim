"""
testcases.py - The formal test-case table of the project.

Every expected value below was worked out BY HAND from the cycle costs in
isa.py (see docs/TEST_LOG.md for the derivations), and is then compared with
what the simulator actually produces. The same cases are used by the unit
tests (tests/test_simulator.py) and by `python main.py test`.
"""

from __future__ import annotations
import os
from dataclasses import dataclass

from .assembler import AssemblerError
from .scenario import load_scenario, build_cpu, integrity_check, ScenarioError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCEN = os.path.join(ROOT, "scenarios")


@dataclass
class Case:
    tc: str
    title: str
    scenario: str
    kind: str            # "valid" or "invalid"
    expected: str
    mode: str | None = None


@dataclass
class Outcome:
    case: Case
    obtained: str
    passed: bool


def _run(case: Case):
    sc = load_scenario(os.path.join(SCEN, case.scenario))
    cpu = build_cpu(sc, mode=case.mode).run()
    base = build_cpu(sc, mode=case.mode, with_events=False).run()
    return sc, cpu, base


def _mem(cpu, label):
    return cpu.mem[cpu.program.symbols[label]]


def _rec(cpu, name):
    return next(r for r in cpu.records if r.name == name)


# ---------------------------------------------------------------- checks
def check(case: Case) -> Outcome:
    tc = case.tc
    try:
        if tc == "TC01":
            _, c, _ = _run(case); s = c.summary()
            ob = f"result={_mem(c,'result')}, cycles={s['total_cycles']}, serviced={s['serviced']}"
            ok = _mem(c, "result") == 210 and s["total_cycles"] == 109 and s["serviced"] == 0
        elif tc == "TC02":
            _, c, b = _run(case); r = _rec(c, "IRQ1"); s = c.summary()
            good, _ = integrity_check(c, b)
            ob = (f"latency={r.latency}, entry={r.entry_cycles}, body={r.body_cycles}, exit={r.exit_cycles}, "
                  f"total={s['total_cycles']}, port2={[v for _, p, v in c.outputs if p == 2]}, "
                  f"state {'restored' if good else 'CORRUPTED'}")
            ok = (r.latency, r.entry_cycles, r.body_cycles, r.exit_cycles, s["total_cycles"]) == (1, 8, 9, 5, 131) \
                and good and (2, 65) in [(p, v) for _, p, v in c.outputs]
        elif tc == "TC03":
            _, c, b = _run(case); r = _rec(c, "IRQ1"); s = c.summary()
            good, _ = integrity_check(c, b)
            ob = f"entry={r.entry_cycles}, exit={r.exit_cycles}, overhead={r.overhead}, total={s['total_cycles']}, result={_mem(c,'result')}"
            ok = (r.entry_cycles, r.exit_cycles, s["total_cycles"]) == (24, 21, 163) and good
        elif tc == "TC04":
            _, c, _ = _run(case); s = c.summary()
            ob = f"order={s['service_order']}, IRQ3 latency={_rec(c,'IRQ3').latency}"
            ok = s["service_order"] == ["IRQ1", "IRQ3"] and _rec(c, "IRQ3").latency == 23
        elif tc == "TC05":
            _, c, b = _run(case); s = c.summary(); good, _ = integrity_check(c, b)
            ob = (f"completion={s['completion_order']}, nesting={s['max_nesting']}, "
                  f"IRQ0 latency={_rec(c,'IRQ0').latency}, result={_mem(c,'result')}")
            ok = s["completion_order"] == ["IRQ0", "IRQ5"] and s["max_nesting"] == 2 \
                and _rec(c, "IRQ0").latency == 1 and good
        elif tc == "TC06":
            _, c, _ = _run(case); s = c.summary()
            ob = f"IRQ3 latency={_rec(c,'IRQ3').latency}, nesting={s['max_nesting']}"
            ok = _rec(c, "IRQ3").latency == 20 and s["max_nesting"] == 1
        elif tc == "TC07":
            _, c, _ = _run(case); s = c.summary()
            ob = f"serviced={s['serviced']}, still pending={s['still_pending']}, cycles={s['total_cycles']}"
            ok = s["serviced"] == 0 and s["still_pending"] == [1] and s["total_cycles"] == 109
        elif tc == "TC08":
            _, c, _ = _run(case)
            ob = f"IRQ1 latency={_rec(c,'IRQ1').latency}, result={_mem(c,'result')}"
            ok = _rec(c, "IRQ1").latency == 10 and _mem(c, "result") == 105
        elif tc == "TC09":
            _, c, _ = _run(case); s = c.summary()
            ob = f"result={_mem(c,'result')}, serviced={s['service_order']}"
            ok = _mem(c, "result") == 144 and s["service_order"] == ["INT8"]
        elif tc == "TC10":
            _, c, b = _run(case); s = c.summary(); good, _ = integrity_check(c, b)
            ob = f"unmapped={s['unmapped']}, result={_mem(c,'result')}, cycles={s['total_cycles']}"
            ok = s["unmapped"] == 1 and good and s["total_cycles"] == 113
        elif tc == "TC11":
            try:
                _run(case)
                ob, ok = "scenario accepted", False
            except ScenarioError as e:
                ob, ok = f"rejected: {e}", "IRQ9 does not exist" in str(e)
        elif tc == "TC12":
            _, c, b = _run(case); good, problems = integrity_check(c, b)
            ob = f"result={_mem(c,'result')}, integrity={'PASS' if good else 'FAIL'}"
            ok = _mem(c, "result") == 190 and not good
        elif tc == "TC13":
            _, c, b = _run(case); good, _ = integrity_check(c, b)
            ob = f"result={_mem(c,'result')}, integrity={'PASS' if good else 'FAIL'}"
            ok = _mem(c, "result") == 210 and good
        elif tc == "TC14":
            _, c, _ = _run(case); s = c.summary()
            ob = f"lost={s['merged_lost']}, rx_count={_mem(c,'rx_count')}"
            ok = s["merged_lost"] == 1 and _mem(c, "rx_count") == 1
        elif tc == "TC15":
            _, c, _ = _run(case)
            ob = f"stopped: {c.fault}"
            ok = c.fault is not None and "invalid opcode 0xFF" in c.fault
        elif tc == "TC16":
            _, c, _ = _run(case); s = c.summary()
            ob = f"stopped: {c.fault} (stack words used={s['max_stack_words']})"
            ok = c.fault is not None and "stack overflow" in c.fault and s["max_stack_words"] == 64
        elif tc == "TC17":
            try:
                _run(case)
                ob, ok = "assembled", False
            except AssemblerError as e:
                ob, ok = f"error: {e}", "line 4" in str(e) and "finish" in str(e)
        elif tc == "TC18":
            res = []
            ok = True
            for m in ("minimal", "full"):
                case.mode = m
                _, c, b = _run(case); good, _ = integrity_check(c, b)
                s = c.summary()
                res.append(f"{m}: result={_mem(c,'result')}, served={s['serviced']}, overhead={s['overhead_pct']:.1f}%")
                ok = ok and good and _mem(c, "result") == 210
            case.mode = None
            ob = "; ".join(res)
        else:
            raise KeyError(tc)
    except Exception as e:                       # an unexpected crash is a FAIL
        return Outcome(case, f"crashed: {type(e).__name__}: {e}", False)
    return Outcome(case, ob, bool(ok))


CASES = [
    Case("TC01", "No interrupts (baseline)", "01_no_interrupts.json", "valid",
         "result=210, cycles=109, serviced=0"),
    Case("TC02", "Single interrupt, minimal save", "02_single_interrupt.json", "valid",
         "latency=1, entry=8, body=9, exit=5, total=131, port2=[65], state restored"),
    Case("TC03", "Single interrupt, full save", "02_single_interrupt.json", "valid",
         "entry=24, exit=21, overhead=45, total=163, result=210", mode="full"),
    Case("TC04", "Simultaneous requests: priority", "03_priority.json", "valid",
         "order=[IRQ1, IRQ3], IRQ3 latency=23"),
    Case("TC05", "Nested interrupt (pre-emption)", "04_nested.json", "valid",
         "completion=[IRQ0, IRQ5], nesting=2, IRQ0 latency=1, result=210"),
    Case("TC06", "Lower priority waits for ISR", "05_pending_lower.json", "valid",
         "IRQ3 latency=20, nesting=1"),
    Case("TC07", "Masked line (IMR)", "06_masked.json", "valid",
         "serviced=0, still pending=[1], cycles=109"),
    Case("TC08", "Interrupts disabled (DI..EI)", "07_critical_section.json", "valid",
         "IRQ1 latency=10, result=105"),
    Case("TC09", "Software interrupt INT 8", "09_software_int.json", "valid",
         "result=144, serviced=[INT8]"),
    Case("TC10", "Unmapped IVT entry", "10_unmapped_vector.json", "invalid",
         "unmapped=1, result=210, cycles=113 (ignored safely)"),
    Case("TC11", "Non-existent IRQ9", "11_invalid_irq.json", "invalid",
         "scenario rejected: IRQ9 does not exist"),
    Case("TC12", "ISR without register save, minimal", "12_unsafe_isr.json", "invalid",
         "result=190 (corrupted), integrity=FAIL detected"),
    Case("TC13", "Same unsafe ISR, full save", "12_unsafe_isr.json", "valid",
         "result=210, integrity=PASS", mode="full"),
    Case("TC14", "Repeated request while pending", "13_burst_merge.json", "valid",
         "lost=1, rx_count=1"),
    Case("TC15", "Invalid opcode", "14_invalid_opcode.json", "invalid",
         "CPU fault: invalid opcode 0xFF"),
    Case("TC16", "Stack overflow", "15_stack_overflow.json", "invalid",
         "CPU fault: stack overflow after 64 words"),
    Case("TC17", "Undefined label in source", "16_assembler_error.json", "invalid",
         "assembler error at line 4: undefined label 'finish'"),
    Case("TC18", "Busy system, both modes", "08_busy_system.json", "valid",
         "result=210 in both modes, state restored"),
]


def run_all():
    return [check(c) for c in CASES]
