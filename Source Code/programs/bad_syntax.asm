; bad_syntax.asm - used by a negative test: 'finish' is never defined
.org 0x010
start:  MOVI R0, 1
        JMP  finish
        HALT
