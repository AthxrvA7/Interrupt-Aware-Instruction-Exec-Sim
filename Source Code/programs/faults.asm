; =====================================================================
; faults.asm - invalid programs used by the negative test cases
;
; start      : jumps into a word that holds an invalid opcode (0xFF)
; recurse    : calls itself forever -> stack overflow
; Select which one runs with the scenario "entry" field.
; =====================================================================
.org 0x010
start:  MOVI  R0, 1
        JMP   bad_code

recurse:
        CALL  recurse        ; never returns -> stack keeps growing

.org 0x040
bad_code: .word 0xFF000000   ; opcode 0xFF does not exist
