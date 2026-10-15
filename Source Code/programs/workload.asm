; =====================================================================
; workload.asm - longer main program used by the overhead experiment
;
; Adds 1 + 2 + ... + 300 = 45150 (fits in 16 bits). Long enough that many
; timer interrupts happen, so the measured overhead is a steady average.
; =====================================================================
.vector 0, timer_isr

.org 0x010
start:  MOVI  R0, 0
        MOVI  R1, 1
        EI
loop:   ADD   R0, R1
        ADDI  R1, 1
        CMPI  R1, 301
        JNZ   loop
        STORE R0, [result]
        OUT   R0, 1
        HALT

.org 0x060
timer_isr:                  ; identical to the timer ISR in demo.asm
        PUSH  R2
        LOAD  R2, [ticks]
        ADDI  R2, 1
        STORE R2, [ticks]
        POP   R2
        IRET

.org 0x180
result: .word 0
ticks:  .word 0
