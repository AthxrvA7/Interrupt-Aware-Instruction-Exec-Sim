"""
main.py - Command-line entry point of the Interrupt-Aware Instruction
Execution Simulator.

Usage
-----
  python main.py list                                  list the scenarios
  python main.py run scenarios/04_nested.json          run one scenario
  python main.py run scenarios/04_nested.json --step   run it one step at a time
  python main.py run scenarios/08_busy_system.json --mode minimal --chart --csv
  python main.py compare scenarios/08_busy_system.json minimal vs full context save
  python main.py sweep                                 overhead vs interrupt-rate experiment
  python main.py test                                  run the formal test-case table
"""

from __future__ import annotations
import argparse
import csv
import glob
import os
import sys

from simulator import display as D
from simulator.assembler import AssemblerError
from simulator.scenario import (load_scenario, build_cpu, integrity_check,
                                ScenarioError)

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "output")


def _out(name):
    os.makedirs(OUT, exist_ok=True)
    return os.path.join(OUT, name)


def _stem(sc):
    return os.path.splitext(sc["_file"])[0]


# ----------------------------------------------------------------- list
def cmd_list(_args):
    D.rule("AVAILABLE SCENARIOS")
    for path in sorted(glob.glob(os.path.join(ROOT, "scenarios", "*.json"))):
        try:
            sc = load_scenario(path)
            print(f" {os.path.basename(path):28} {sc.get('name', '')}")
        except ScenarioError:
            print(f" {os.path.basename(path):28} (invalid scenario - used by a negative test)")


# ----------------------------------------------------------------- run
def _step_interactively(cpu):
    print(D.c("\n Step mode: [Enter] next step   r = registers   c = run to end   q = quit", "bold"))
    D.trace_header()
    shown = 0
    auto = False
    while True:
        running = cpu.step()
        for t in cpu.trace[shown:]:
            D.print_trace_entry(t)
        shown = len(cpu.trace)
        if not running:
            break
        if auto:
            continue
        cmd = input(D.c("   step> ", "dim")).strip().lower()
        if cmd == "q":
            cpu.stop_reason = "stopped by user"
            break
        if cmd == "c":
            auto = True
        if cmd == "r":
            print("   " + "  ".join(f"R{i}={v}" for i, v in enumerate(cpu.regs)) +
                  f"  PC=0x{cpu.pc:03X} SP=0x{cpu.sp:03X} FLAGS={cpu.flags_text()}"
                  f"  IRR={cpu.pic.irr:08b} ISR={cpu.pic.isr:08b} IMR={cpu.pic.imr:08b}")


def save_csv(cpu, stem):
    trace_path = _out(f"{stem}_{cpu.mode}_trace.csv")
    with open(trace_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["cycle", "cycles", "depth", "kind", "pc", "event", "detail"])
        for t in cpu.trace:
            w.writerow([t.cycle, t.cycles, t.depth, t.kind, f"0x{t.pc:03X}", t.text, t.detail])
    int_path = _out(f"{stem}_{cpu.mode}_interrupts.csv")
    with open(int_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["seq", "interrupt", "raised", "accepted", "latency", "isr_start", "done",
                    "entry_cycles", "body_cycles", "exit_cycles", "overhead", "depth", "nested_in", "status"])
        for r in cpu.records:
            w.writerow([r.seq, r.name, r.raised, r.accepted, r.latency, r.isr_start, r.done,
                        r.entry_cycles, r.body_cycles, r.exit_cycles, r.overhead, r.depth,
                        r.parent or "", r.status])
    return trace_path, int_path


def cmd_run(args):
    sc = load_scenario(args.scenario)
    cpu = build_cpu(sc, mode=args.mode)
    D.print_header(sc, cpu)

    if args.step:
        _step_interactively(cpu)
    else:
        cpu.run()
        if not args.no_trace:
            D.rule("EXECUTION TRACE  (indent = nesting depth, >> = interrupt hardware action)")
            D.print_trace(cpu, limit=None if args.full_trace else 150)

    D.print_interrupt_log(cpu)
    D.print_overhead(cpu)
    D.print_state(cpu)
    if cpu.fault:
        D.rule("STATE INTEGRITY CHECK")
        print(" Not applicable - the program stopped with a CPU fault (see above).")
    elif cpu.stop_reason == "HALT executed":
        baseline = build_cpu(sc, mode=args.mode, with_events=False).run()
        ok, problems = integrity_check(cpu, baseline)
        D.print_integrity(ok, problems)

    stem = _stem(sc)
    if args.csv:
        for p in save_csv(cpu, stem):
            print(f" saved {os.path.relpath(p, ROOT)}")
    if args.chart:
        from simulator.visualize import timeline_chart
        p = timeline_chart(cpu, _out(f"{stem}_{cpu.mode}_timeline.png"),
                           title=f"{sc.get('name', stem)} - {cpu.mode} context save")
        print(f" saved {os.path.relpath(p, ROOT)}")


# ----------------------------------------------------------------- compare
def cmd_compare(args):
    sc = load_scenario(args.scenario)
    D.rule(f"MINIMAL vs FULL CONTEXT SAVE: {sc.get('name', '')}")
    rows = []
    for mode in ("minimal", "full"):
        cpu = build_cpu(sc, mode=mode).run()
        base = build_cpu(sc, mode=mode, with_events=False).run()
        ok, _ = integrity_check(cpu, base)
        rows.append((mode, cpu.summary(), ok))
        if args.chart:
            from simulator.visualize import timeline_chart
            timeline_chart(cpu, _out(f"{_stem(sc)}_{mode}_timeline.png"),
                           title=f"{sc.get('name', '')} - {mode} context save")
    fields = [("Words saved per interrupt", lambda s: "2 (PC, FLAGS)" if s["mode"] == "minimal" else "10 (PC, FLAGS, R0-R7)"),
              ("Total cycles", lambda s: s["total_cycles"]),
              ("Main program cycles", lambda s: s["main_cycles"]),
              ("ISR body cycles", lambda s: s["isr_cycles"]),
              ("Overhead cycles (entry+exit)", lambda s: s["overhead_cycles"]),
              ("Overhead %", lambda s: f"{s['overhead_pct']:.1f}%"),
              ("Avg overhead / interrupt", lambda s: f"{s['avg_overhead_per_int']:.1f}"),
              ("Interrupts serviced", lambda s: s["serviced"]),
              ("Avg latency (cycles)", lambda s: f"{s['avg_latency']:.1f}"),
              ("Max stack used (words)", lambda s: s["max_stack_words"])]
    print(D.c(f" {'Metric':<32}{'minimal':>24}{'full':>24}", "bold"))
    for name, fn in fields:
        print(f" {name:<32}{str(fn(rows[0][1])):>24}{str(fn(rows[1][1])):>24}")
    print(f" {'State integrity':<32}{'PASS' if rows[0][2] else 'FAIL':>24}{'PASS' if rows[1][2] else 'FAIL':>24}")
    if args.chart:
        print(f" saved timeline charts to {os.path.relpath(OUT, ROOT)}/")


# ----------------------------------------------------------------- sweep
def cmd_sweep(args):
    from simulator.experiments import sweep_timer, single_interrupt_cost
    D.rule("EXPERIMENT: timer interrupt rate vs. service overhead (workload.asm, IRQ0 periodic)")
    rows = sweep_timer()
    print(D.c(f" {'period':>6} | {'minimal: overhead':>17} {'load':>6} {'finish@':>8} | "
              f"{'full: overhead':>14} {'load':>6} {'finish@':>8}", "bold"))
    by = {(r["mode"], r["period"]): r for r in rows}
    for p in sorted({r["period"] for r in rows}):
        a, b = by[("minimal", p)], by[("full", p)]
        fa = a["total_cycles"] if a["finished"] else "LIVELOCK"
        fb = b["total_cycles"] if b["finished"] else "LIVELOCK"
        print(f" {p:>6} | {a['overhead_pct']:>16.1f}% {a['load_pct']:>5.1f}% {fa:>8} | "
              f"{b['overhead_pct']:>13.1f}% {b['load_pct']:>5.1f}% {fb:>8}")
    costs = single_interrupt_cost()
    print(D.c("\n Cost of ONE timer interrupt (cycles):", "bold"))
    for mode, parts in costs.items():
        print(f"   {mode:8} " + ", ".join(f"{k}={v}" for k, v in parts.items()) + f"  -> total {sum(parts.values())}")
    with open(_out("sweep_results.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"\n saved output/sweep_results.csv")
    if args.chart:
        from simulator.visualize import sweep_charts, cost_chart
        sweep_charts(rows, _out("sweep_overhead.png"), _out("sweep_completion.png"))
        cost_chart(costs, _out("cost_per_interrupt.png"))
        print(" saved output/sweep_overhead.png, output/sweep_completion.png, output/cost_per_interrupt.png")


# ----------------------------------------------------------------- test
def cmd_test(_args):
    from simulator.testcases import run_all
    D.rule("TEST CASES  (expected values worked out by hand, see docs/TEST_LOG.md)")
    outcomes = run_all()
    for o in outcomes:
        status = D.c("PASS", "green") if o.passed else D.c("FAIL", "red")
        print(f" {o.case.tc}  [{status}]  {o.case.title}  ({o.case.kind})")
        print(D.c(f"        input   : scenarios/{o.case.scenario}"
                  + (f"  --mode {o.case.mode}" if o.case.mode else ""), "dim"))
        print(f"        expected: {o.case.expected}")
        print(f"        obtained: {o.obtained}")
    passed = sum(o.passed for o in outcomes)
    D.rule(f"{passed}/{len(outcomes)} test cases passed")
    with open(_out("test_results.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "title", "type", "input", "expected", "obtained", "status"])
        for o in outcomes:
            w.writerow([o.case.tc, o.case.title, o.case.kind,
                        o.case.scenario + (f" --mode {o.case.mode}" if o.case.mode else ""),
                        o.case.expected, o.obtained, "PASS" if o.passed else "FAIL"])
    return 0 if passed == len(outcomes) else 1


# ----------------------------------------------------------------- main
def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Interrupt-Aware Instruction Execution Simulator (COA project)")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--no-color", action="store_true", help="plain text output (no ANSI colours)")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("list", parents=[common], help="list the scenarios")

    p = sub.add_parser("run", parents=[common], help="run one scenario")
    p.add_argument("scenario", help="path to a scenario .json file")
    p.add_argument("--mode", choices=["minimal", "full"], help="override the context-save mode")
    p.add_argument("--step", action="store_true", help="single-step: press Enter for each step")
    p.add_argument("--full-trace", action="store_true", help="print every trace line")
    p.add_argument("--no-trace", action="store_true", help="only print the results")
    p.add_argument("--chart", action="store_true", help="save a timeline chart (needs matplotlib)")
    p.add_argument("--csv", action="store_true", help="save trace and interrupt log as CSV")

    p = sub.add_parser("compare", parents=[common], help="compare minimal vs full context save")
    p.add_argument("scenario")
    p.add_argument("--chart", action="store_true")

    p = sub.add_parser("sweep", parents=[common], help="overhead vs interrupt-rate experiment")
    p.add_argument("--chart", action="store_true")

    sub.add_parser("test", parents=[common], help="run all test cases")

    args = parser.parse_args(argv)
    D.COLOR = not getattr(args, "no_color", False) and sys.stdout.isatty()
    D.enable_windows_ansi()

    commands = {"list": cmd_list, "run": cmd_run, "compare": cmd_compare,
                "sweep": cmd_sweep, "test": cmd_test}
    if args.command is None:
        parser.print_help()
        print()
        cmd_list(args)
        return 0
    try:
        return commands[args.command](args) or 0
    except (ScenarioError, AssemblerError, ValueError, FileNotFoundError) as e:
        print(D.c(f"\n ERROR: {e}", "red"))
        return 2


if __name__ == "__main__":
    sys.exit(main())
