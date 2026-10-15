"""
assembler.py - Two-pass assembler for the simulated CPU.

Pass 1 walks the source, works out the address of every line and records
labels in a symbol table. Pass 2 converts each instruction into a 32-bit
machine word, replacing label names by their addresses.

Syntax
------
    ; comment
    label:  MNEMONIC operand, operand     ; comment
    .org   0x40            ; continue placing code / data at address 0x40
    .vector 1, kbd_isr     ; IVT[1] = address of label kbd_isr
    count: .word 0         ; reserve one data word with initial value 0

Registers are written R0..R7. Numbers may be decimal (25) or hex (0x19).
A memory operand may be written as [label], [0x1A0], label or 0x1A0.
"""

from __future__ import annotations
from dataclasses import dataclass, field

from .isa import (OPCODES, Instruction, MEM_SIZE, IVT_SIZE, IVT_BASE,
                  CODE_START, NUM_REGS)


class AssemblerError(Exception):
    """Raised for any error in the source program, with its line number."""

    def __init__(self, line_no: int, message: str):
        super().__init__(f"line {line_no}: {message}")
        self.line_no = line_no


@dataclass
class Program:
    """Result of assembling: a memory image plus helpful lookup tables."""
    memory: list                                  # MEM_SIZE words
    symbols: dict                                 # label -> address
    listing: dict = field(default_factory=dict)   # address -> source text
    entry: int = CODE_START                       # address of first instruction
    vectors: dict = field(default_factory=dict)   # vector number -> ISR address


def _parse_number(token: str, line_no: int) -> int:
    try:
        return int(token, 0)          # handles 25, 0x19, 0b101
    except ValueError:
        raise AssemblerError(line_no, f"'{token}' is not a valid number") from None


def _parse_register(token: str, line_no: int) -> int:
    t = token.upper()
    if len(t) >= 2 and t[0] == "R" and t[1:].isdigit():
        n = int(t[1:])
        if 0 <= n < NUM_REGS:
            return n
    raise AssemblerError(line_no, f"'{token}' is not a register (use R0-R{NUM_REGS - 1})")


def _split_line(raw: str):
    """Return (label, mnemonic, [operands]) for one source line."""
    line = raw.split(";", 1)[0].strip()
    if not line:
        return None, None, []
    label = None
    if ":" in line:
        label, line = line.split(":", 1)
        label = label.strip()
        line = line.strip()
    if not line:
        return label, None, []
    parts = line.split(None, 1)
    mnemonic = parts[0].upper()
    operands = [p.strip() for p in parts[1].split(",")] if len(parts) > 1 else []
    return label, mnemonic, operands


def assemble(source: str) -> Program:
    """Assemble source text into a Program. Raises AssemblerError on mistakes."""
    lines = source.splitlines()

    # ---------------- pass 1: addresses and labels ----------------
    symbols = {}
    address = CODE_START
    entry = None
    for line_no, raw in enumerate(lines, start=1):
        label, mnemonic, operands = _split_line(raw)
        if label is not None:
            if not label.isidentifier():
                raise AssemblerError(line_no, f"bad label name '{label}'")
            if label in symbols:
                raise AssemblerError(line_no, f"label '{label}' defined twice")
            symbols[label] = address
        if mnemonic is None:
            continue
        if mnemonic == ".ORG":
            if len(operands) != 1:
                raise AssemblerError(line_no, ".org needs one address")
            address = _parse_number(operands[0], line_no)
        elif mnemonic == ".VECTOR":
            pass                                  # takes no memory
        elif mnemonic == ".WORD" or mnemonic in OPCODES:
            if mnemonic in OPCODES and entry is None:
                entry = address
            address += 1
        else:
            raise AssemblerError(line_no, f"unknown instruction '{mnemonic}'")
        if address > MEM_SIZE:
            raise AssemblerError(line_no, "program does not fit in memory")

    def resolve(token: str, line_no: int) -> int:
        """Turn a label or number (optionally in [brackets]) into a value."""
        t = token.strip()
        if t.startswith("[") and t.endswith("]"):
            t = t[1:-1].strip()
        if t in symbols:
            return symbols[t]
        if t and (t[0].isdigit() or t[0] == "-"):
            return _parse_number(t, line_no)
        raise AssemblerError(line_no, f"undefined label '{t}'")

    # ---------------- pass 2: generate machine code ----------------
    memory = [0] * MEM_SIZE
    listing = {}
    vectors = {}
    address = CODE_START
    for line_no, raw in enumerate(lines, start=1):
        _, mnemonic, operands = _split_line(raw)
        if mnemonic is None:
            continue
        if mnemonic == ".ORG":
            address = _parse_number(operands[0], line_no)
            continue
        if mnemonic == ".VECTOR":
            if len(operands) != 2:
                raise AssemblerError(line_no, ".vector needs: number, label")
            vec = _parse_number(operands[0], line_no)
            if not 0 <= vec < IVT_SIZE:
                raise AssemblerError(line_no, f"vector {vec} outside IVT (0-{IVT_SIZE - 1})")
            target = resolve(operands[1], line_no)
            memory[IVT_BASE + vec] = target
            vectors[vec] = target
            continue
        if mnemonic == ".WORD":
            value = resolve(operands[0], line_no) if operands else 0
            memory[address] = value & 0xFFFFFFFF
            listing[address] = raw.strip()
            address += 1
            continue

        code, pattern, _ = OPCODES[mnemonic]
        if len(operands) != len(pattern):
            raise AssemblerError(
                line_no, f"{mnemonic} expects {len(pattern)} operand(s), got {len(operands)}")
        ins = Instruction(mnemonic)
        if pattern == "r":
            ins.rd = _parse_register(operands[0], line_no)
        elif pattern == "rr":
            ins.rd = _parse_register(operands[0], line_no)
            ins.rs = _parse_register(operands[1], line_no)
        elif pattern in ("ri", "ra"):
            ins.rd = _parse_register(operands[0], line_no)
            ins.imm = resolve(operands[1], line_no)
        elif pattern in ("a", "i"):
            ins.imm = resolve(operands[0], line_no)
        if not -0x8000 <= ins.imm <= 0xFFFF:
            raise AssemblerError(line_no, f"value {ins.imm} does not fit in 16 bits")
        memory[address] = ins.encode()
        listing[address] = raw.split(";", 1)[0].strip()
        address += 1

    # execution starts at the label 'start' if present, else the first instruction
    if "start" in symbols:
        entry = symbols["start"]
    return Program(memory=memory, symbols=symbols, listing=listing,
                   entry=entry if entry is not None else CODE_START,
                   vectors=vectors)


def assemble_file(path: str) -> Program:
    with open(path, encoding="utf-8") as f:
        return assemble(f.read())
