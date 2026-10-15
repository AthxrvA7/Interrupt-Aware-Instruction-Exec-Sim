; =====================================================================
; unsafe_isr.asm - an ISR that forgets to save the register it uses
;
; Same main program as demo.asm, but the timer ISR changes R0 (the running
; sum) without PUSH/POP. In "minimal" context mode the hardware saves only
; PC and FLAGS, so the main program's sum gets corrupted. In "full" mode
; the hardware saves R0-R7 as well, so the answer is still correct.
; =====================================================================
.vector 0, bad_timer_isr

.org 0x010
start:  MOVI  R0, 0
        MOVI  R1, 1
        EI
loop:   ADD   R0, R1
        ADDI  R1, 1
        CMPI  R1, 21
        JNZ   loop
        STORE R0, [result]
        OUT   R0, 1
        HALT

.org 0x060
bad_timer_isr:
        LOAD  R0, [ticks]   ; BUG: R0 is overwritten and never restored
        ADDI  R0, 1
        STORE R0, [ticks]
        IRET

.org 0x180
result: .word 0
ticks:  .word 0
