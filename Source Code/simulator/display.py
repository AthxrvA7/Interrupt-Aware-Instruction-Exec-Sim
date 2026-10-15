"""
display.py - Console output: trace table, interrupt log, overhead report,
final CPU state. Uses ANSI colours (disable with --no-color).
"""

from __future__ import annotations
import os
import sys

from .isa import IVT_SIZE, IVT_BASE, NUM_REGS

COLOR = True

_CODES = {"dim": "2", "bold": "1", "red": "31", "green": "32", "yellow": "33",
          "blue": "34", "magenta": "35", "cyan": "36"}

KIND_COLOR = {"EXEC": None, "IRQ": "yellow", "ACCEPT": "magenta", "VECTOR": "cyan",
              "SAVE": "blue", "RESTORE": "blue", "MERGED": "red", "UNMAPPED": "red",
              "FAULT": "red", "HALT": "green"}


def enable_windows_ansi():
    """Windows 10+ terminals understand ANSI colours once VT mode is switched on."""
    if os.name == "nt":
        os.system("")


def c(text, *styles) -> str:
    if not COLOR or not styles or styles == (None,):
        return str(text)
    codes = ";".join(_CODES[s] for s in styles if s)
    return f"\033[{codes}m{text}\033[0m"


def rule(title=""):
    line = "=" * 92
    if title:
        print(c(f"\n{line}\n {title}\n{line}", "bold"))
    else:
        print(line)


# ---------------------------------------------------------------- header
def print_header(sc: dict, cpu):
    rule(f"SCENARIO: {sc.get('name', sc.get('_file', ''))}")
    if sc.get("description"):
        print(f" {sc['description']}")
    print(f" Program      : {sc['program']}")
    print(f" Context save : {cpu.mode}  "
          f"({'PC + FLAGS' if cpu.mode == 'minimal' else 'PC + FLAGS + R0-R7'} pushed by hardware)")
    masked = [n for n in range(8) if cpu.pic.imr & (1 << n)]
    print(f" Masked IRQs  : {masked if masked else 'none'}")
    ev = ", ".join(f"IRQ{irq}@{cyc}" for cyc, irq in cpu.events[:12])
    more = f" ... (+{len(cpu.events) - 12} more)" if len(cpu.events) > 12 else ""
    print(f" Device events: {ev if ev else 'none'}{more}")
    print_ivt(cpu)


def print_ivt(cpu):
    names = {addr: name for name, addr in cpu.program.symbols.items()}
    print(c("\n Interrupt Vector Table", "bold"))
    for v in range(IVT_SIZE):
        addr = cpu.mem[IVT_BASE + v] & 0xFFFF
        src = f"IRQ{v}" if v < 8 else f"INT {v}"
        if addr:
            print(f"   [{v:2}] {src:6} -> 0x{addr:03X}  {names.get(addr, '')}")
    empty = [v for v in range(IVT_SIZE) if not cpu.mem[IVT_BASE + v]]
    print(c(f"   (empty vectors: {empty})", "dim"))


# ---------------------------------------------------------------- trace
def trace_header():
    print(c(f"\n {'CYCLE':>6} {'+CYC':>4}  {'PC':5} {'EVENT':<46} DETAIL", "bold"))
    print(" " + "-" * 91)


def print_trace_entry(t):
    indent = "  " * t.depth
    if t.kind == "EXEC" or t.kind == "HALT":
        what = f"{indent}{t.text}"
    else:
        what = f"{indent}>> {t.text}"
    col = KIND_COLOR.get(t.kind)
    cyc = f"{t.cycles:>4}" if t.cycles else "    "
    print(f" {t.cycle:>6} {cyc}  {t.pc:03X}   {c(f'{what:<46}', col)} {c(t.detail, 'dim')}")


def print_trace(cpu, limit=None):
    trace_header()
    entries = cpu.trace if limit is None else cpu.trace[:limit]
    for t in entries:
        print_trace_entry(t)
    if limit is not None and len(cpu.trace) > limit:
        print(c(f"   ... {len(cpu.trace) - limit} more trace lines (use --full-trace)", "dim"))


# ---------------------------------------------------------------- results
def print_interrupt_log(cpu):
    rule("INTERRUPT LOG (all times in clock cycles)")
    if not cpu.records:
        print(" No interrupts were serviced.")
        return
    hdr = (f" {'#':>2} {'INT':6} {'RAISED':>6} {'ACCEPT':>6} {'LATENCY':>7} {'ISR@':>5} "
           f"{'DONE':>5} {'ENTRY':>5} {'BODY':>5} {'EXIT':>5} {'OVERHD':>6} {'DEPTH':>5} STATUS")
    print(c(hdr, "bold"))
    for r in cpu.records:
        nested = f" (inside #{r.parent})" if r.parent else ""
        print(f" {r.seq:>2} {r.name:6} {r.raised:>6} {r.accepted:>6} {r.latency:>7} "
              f"{r.isr_start if r.isr_start >= 0 else '-':>5} {r.done if r.done >= 0 else '-':>5} "
              f"{r.entry_cycles:>5} {r.body_cycles:>5} {r.exit_cycles:>5} {r.overhead:>6} "
              f"{r.depth:>5} {r.status}{nested}")


def _bar(value, total, width=40):
    n = int(round(width * value / total)) if total else 0
    return "#" * n


def print_overhead(cpu):
    s = cpu.summary()
    rule("SERVICE OVERHEAD")
    total = s["total_cycles"]
    rows = [("Main program", s["main_cycles"], "green"),
            ("ISR bodies (useful work)", s["isr_cycles"], "cyan"),
            ("Entry overhead (ack+vector+save)", s["entry_cycles"], "yellow"),
            ("Exit overhead (IRET+restore)", s["exit_cycles"], "yellow")]
    for name, v, col in rows:
        pct = 100.0 * v / total if total else 0
        print(f" {name:<34} {v:>6} cycles  {pct:5.1f}%  {c(_bar(v, total), col)}")
    print(f" {'TOTAL':<34} {total:>6} cycles")
    print()
    print(f" Interrupts serviced          : {s['serviced']}"
          f"   (unmapped: {s['unmapped']}, lost: {s['merged_lost']}, still pending: {s['still_pending']})")
    overhead_text = c(f"{s['overhead_pct']:.1f}%", "bold")
    print(f" Service overhead             : {overhead_text} of all cycles"
          f"  (avg {s['avg_overhead_per_int']:.1f} cycles per interrupt)")
    print(f" Total interrupt load         : {s['interrupt_load_pct']:.1f}% of all cycles (overhead + ISR bodies)")
    print(f" Latency  (request -> accept) : avg {s['avg_latency']:.1f}, max {s['max_latency']} cycles")
    print(f" Response (request -> ISR)    : avg {s['avg_response']:.1f} cycles")
    print(f" Max nesting depth            : {s['max_nesting']}     Max stack used: {s['max_stack_words']} words")
    print(f" Service order (accepted)     : {' -> '.join(s['service_order']) or '-'}")
    print(f" Completion order             : {' -> '.join(s['completion_order']) or '-'}")


def print_state(cpu):
    rule("FINAL CPU STATE")
    regs = "  ".join(f"R{i}={cpu.regs[i]}" for i in range(NUM_REGS))
    print(f" {regs}")
    print(f" PC=0x{cpu.pc:03X}  SP=0x{cpu.sp:03X}  FLAGS={cpu.flags_text()} (I=IE C N Z)  cycles={cpu.cycle}")
    print(f" Stopped because: {cpu.stop_reason}")
    if cpu.outputs:
        outs = ", ".join(f"port{p}={v}" + (f"('{chr(v)}')" if p == 2 and 32 <= v < 127 else "")
                         for _, p, v in cpu.outputs)
        print(f" Output ports   : {outs}")
    data = [(n, a) for n, a in cpu.program.symbols.items() if a >= 0x180]
    if data:
        print(" Data memory    : " + ", ".join(f"{n}={cpu.mem[a]}" for n, a in sorted(data, key=lambda x: x[1])))


def print_integrity(ok, problems):
    rule("STATE INTEGRITY CHECK (compared with an interrupt-free run)")
    if ok:
        print(c(" PASS - the main program finished with exactly the same registers and result,", "green"))
        print(c("        so every interrupt saved and restored the CPU state correctly.", "green"))
    else:
        print(c(" FAIL - interrupts changed the main program's state:", "red"))
        for p in problems:
            print(c(f"   - {p}", "red"))


def flush():
    sys.stdout.flush()
