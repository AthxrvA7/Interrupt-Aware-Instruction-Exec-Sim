"""Interrupt-Aware Instruction Execution Simulator (COA project)."""
from .isa import Instruction, decode, OPCODES
from .assembler import assemble, assemble_file, AssemblerError, Program
from .pic import InterruptController
from .cpu import CPU, CPUFault, InterruptRecord, CONTEXT_MODES
