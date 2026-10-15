"""
isa.py - Instruction Set Architecture of the simulated CPU.

Every instruction is one 32-bit word with a fixed format:

    31        24 23    20 19    16 15                     0
    +-----------+--------+--------+------------------------+
    |  opcode   |   rd   |   rs   |   imm / address (16)   |
    +-----------+--------+--------+------------------------+

    opcode : which operation to perform (8 bits)
    rd     : destination register number R0-R7 (4 bits)
    rs     : source register number R0-R7 (4 bits)
    imm    : immediate value, memory address or port/vector number (16 bits)

A fixed-length format keeps decoding simple: the PC always moves by one word.
"""

from __future__ import annotations
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Machine parameters
# ---------------------------------------------------------------------------
NUM_REGS = 8            # general purpose registers R0..R7
WORD_MASK = 0xFFFF      # registers hold 16-bit values
MEM_SIZE = 512          # memory size in words

IVT_BASE = 0x000        # Interrupt Vector Table starts at address 0
IVT_SIZE = 16           # 16 vectors: 0-7 hardware IRQs, 8-15 software INT
CODE_START = 0x010      # default start of code (just after the IVT)
STACK_LIMIT = 0x1C0     # lowest legal stack address (stack is 0x1C0-0x1FF)
STACK_TOP = 0x200       # SP starts here; stack grows downwards

# FLAGS register bits
FLAG_Z = 1 << 0         # Zero: last result was zero
FLAG_N = 1 << 1         # Negative: bit 15 of last result was 1
FLAG_C = 1 << 2         # Carry / borrow out of the last add / subtract
FLAG_IE = 1 << 3        # Interrupt Enable: CPU accepts maskable interrupts


# ---------------------------------------------------------------------------
# Opcode table
#   name -> (opcode number, operand pattern, execution cycles)
#
# Operand patterns:
#   ""      no operands                       e.g. HALT
#   "r"     one register                      e.g. PUSH R1
#   "rr"    register, register                e.g. ADD R0, R1
#   "ri"    register, immediate               e.g. MOVI R0, 10
#   "ra"    register, memory address          e.g. LOAD R0, [count]
#   "a"     address (jump target)             e.g. JMP loop
#   "i"     immediate (vector number)         e.g. INT 8
#
# Cycle costs follow the usual textbook idea: register operations are cheap,
# anything that touches memory (load, store, stack, jumps that refill the
# fetch) costs more.
# ---------------------------------------------------------------------------
OPCODES = {
    "NOP":   (0x00, "",   1),
    "HALT":  (0x01, "",   1),
    "MOVI":  (0x02, "ri", 1),
    "MOV":   (0x03, "rr", 1),
    "LOAD":  (0x04, "ra", 3),
    "STORE": (0x05, "ra", 3),
    "ADD":   (0x06, "rr", 1),
    "ADDI":  (0x07, "ri", 1),
    "SUB":   (0x08, "rr", 1),
    "SUBI":  (0x09, "ri", 1),
    "CMP":   (0x0A, "rr", 1),
    "CMPI":  (0x0B, "ri", 1),
    "JMP":   (0x0C, "a",  2),
    "JZ":    (0x0D, "a",  2),
    "JNZ":   (0x0E, "a",  2),
    "CALL":  (0x0F, "a",  3),
    "RET":   (0x10, "",   3),
    "PUSH":  (0x11, "r",  2),
    "POP":   (0x12, "r",  2),
    "EI":    (0x13, "",   1),
    "DI":    (0x14, "",   1),
    "IRET":  (0x15, "",   1),   # + cost of restoring the saved context
    "INT":   (0x16, "i",  1),   # + cost of the interrupt entry sequence
    "OUT":   (0x17, "ri", 2),   # OUT Rs, port  -> write register to an output port
}

# reverse lookup: opcode number -> mnemonic
OPCODE_NAMES = {code: name for name, (code, _, _) in OPCODES.items()}

# ---------------------------------------------------------------------------
# Cost of the interrupt sequence (in clock cycles)
# ---------------------------------------------------------------------------
CYCLES_ACK = 2          # interrupt acknowledge bus cycles (8086 issues two INTA pulses)
CYCLES_VECTOR = 2       # read the ISR address from the IVT in memory
CYCLES_PER_PUSH = 2     # one stack write
CYCLES_PER_POP = 2      # one stack read


@dataclass
class Instruction:
    """A decoded instruction."""
    name: str
    rd: int = 0
    rs: int = 0
    imm: int = 0

    def encode(self) -> int:
        """Pack the fields into one 32-bit machine word."""
        code = OPCODES[self.name][0]
        return (code << 24) | ((self.rd & 0xF) << 20) | ((self.rs & 0xF) << 16) | (self.imm & 0xFFFF)

    def text(self) -> str:
        """Human readable assembly form, used in the trace."""
        pattern = OPCODES[self.name][1]
        if pattern == "":
            return self.name
        if pattern == "r":
            return f"{self.name} R{self.rd}"
        if pattern == "rr":
            return f"{self.name} R{self.rd}, R{self.rs}"
        if pattern == "ri":
            return f"{self.name} R{self.rd}, {self.imm}"
        if pattern == "ra":
            return f"{self.name} R{self.rd}, [0x{self.imm:03X}]"
        if pattern == "a":
            return f"{self.name} 0x{self.imm:03X}"
        if pattern == "i":
            return f"{self.name} {self.imm}"
        return self.name


def decode(word: int) -> Instruction:
    """Unpack a 32-bit machine word. Raises ValueError for an unknown opcode."""
    code = (word >> 24) & 0xFF
    if code not in OPCODE_NAMES:
        raise ValueError(f"invalid opcode 0x{code:02X} in word 0x{word:08X}")
    return Instruction(
        name=OPCODE_NAMES[code],
        rd=(word >> 20) & 0xF,
        rs=(word >> 16) & 0xF,
        imm=word & 0xFFFF,
    )
