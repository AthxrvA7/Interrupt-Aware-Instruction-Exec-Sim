"""
scenario.py - Load a test scenario (JSON) and build a ready-to-run CPU.

A scenario says which program to run and when each device raises its
interrupt. Example:

{
  "name": "Nested interrupts",
  "description": "Disk ISR is pre-empted by the timer",
  "program": "../programs/demo.asm",
  "mode": "full",                 # "minimal" or "full" context save
  "masked": [2],                  # IRQ lines masked in the IMR (optional)
  "entry": "start",               # label to start from (optional)
  "events":   [ {"cycle": 20, "irq": 5}, {"cycle": 30, "irq": 0} ],
  "periodic": [ {"irq": 0, "start": 10, "period": 40} ],
  "max_cycles": 5000
}
"""

from __future__ import annotations
import json
import os

from .assembler import assemble_file
from .cpu import CPU, CONTEXT_MODES
from .pic import NUM_IRQ


class ScenarioError(Exception):
    """The scenario file itself is invalid."""


def load_scenario(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        try:
            sc = json.load(f)
        except json.JSONDecodeError as e:
            raise ScenarioError(f"{path}: not valid JSON ({e})") from None
    sc["_dir"] = os.path.dirname(os.path.abspath(path))
    sc["_file"] = os.path.basename(path)
    validate(sc)
    return sc


def validate(sc: dict):
    """Check every field so that mistakes give a clear message."""
    if "program" not in sc:
        raise ScenarioError("scenario has no 'program'")
    mode = sc.get("mode", "full")
    if mode not in CONTEXT_MODES:
        raise ScenarioError(f"mode '{mode}' is invalid, use one of {CONTEXT_MODES}")
    for irq in sc.get("masked", []):
        if not isinstance(irq, int) or not 0 <= irq < NUM_IRQ:
            raise ScenarioError(f"masked IRQ {irq} is invalid (valid lines are 0-{NUM_IRQ - 1})")
    for ev in sc.get("events", []):
        irq, cyc = ev.get("irq"), ev.get("cycle")
        if not isinstance(irq, int) or not 0 <= irq < NUM_IRQ:
            raise ScenarioError(f"event {ev}: IRQ{irq} does not exist (valid lines are 0-{NUM_IRQ - 1})")
        if not isinstance(cyc, int) or cyc < 0:
            raise ScenarioError(f"event {ev}: cycle must be a non-negative integer")
    for p in sc.get("periodic", []):
        irq = p.get("irq")
        if not isinstance(irq, int) or not 0 <= irq < NUM_IRQ:
            raise ScenarioError(f"periodic source {p}: IRQ{irq} does not exist")
        if not isinstance(p.get("period"), int) or p["period"] <= 0:
            raise ScenarioError(f"periodic source {p}: period must be a positive integer")


def program_path(sc: dict) -> str:
    return os.path.normpath(os.path.join(sc.get("_dir", "."), sc["program"]))


def build_cpu(sc: dict, mode: str | None = None, with_events: bool = True) -> CPU:
    """Create a CPU from a scenario. mode overrides the scenario's mode.
    with_events=False gives the interrupt-free baseline run."""
    program = assemble_file(program_path(sc))
    if "entry" in sc:
        if sc["entry"] not in program.symbols:
            raise ScenarioError(f"entry label '{sc['entry']}' not found in program")
        program.entry = program.symbols[sc["entry"]]
    cpu = CPU(program, mode=mode or sc.get("mode", "full"),
              masked=sc.get("masked", []), max_cycles=sc.get("max_cycles", 20000))
    if with_events:
        for ev in sc.get("events", []):
            cpu.schedule(ev["cycle"], ev["irq"])
        for p in sc.get("periodic", []):
            cpu.schedule_periodic(p["irq"], p.get("start", 0), p["period"], p.get("until"))
    return cpu


def integrity_check(cpu: CPU, baseline: CPU) -> tuple[bool, list]:
    """Interrupts must be invisible to the main program: final registers and
    the 'result' word must equal those of an interrupt-free run."""
    problems = []
    for i in range(len(cpu.regs)):
        if cpu.regs[i] != baseline.regs[i]:
            problems.append(f"R{i} = {cpu.regs[i]} (expected {baseline.regs[i]})")
    addr = cpu.program.symbols.get("result")
    if addr is not None and cpu.mem[addr] != baseline.mem[addr]:
        problems.append(f"result = {cpu.mem[addr]} (expected {baseline.mem[addr]})")
    if cpu.fault and not baseline.fault:
        problems.append("CPU fault: " + cpu.fault)
    return (not problems), problems
