; =====================================================================
; critical_section.asm - interrupts disabled with DI ... EI
;
; The main program updates a shared counter. The update must not be
; interrupted, so it is wrapped in DI / EI. A keyboard interrupt that
; arrives inside this region has to wait until EI.
; =====================================================================
.vector 1, kbd_isr

.org 0x010
start:  MOVI  R0, 5
        EI
        NOP
        NOP
        DI                  ; ---- critical section starts ----
        LOAD  R1, [shared]
        ADD   R1, R0
        NOP
        NOP
        NOP
        STORE R1, [shared]
        EI                  ; ---- critical section ends ------
        NOP
        NOP
        STORE R1, [result]
        OUT   R1, 1
        HALT

.org 0x060
kbd_isr:
        PUSH  R3
        LOAD  R3, [kbd_data]
        OUT   R3, 2
        POP   R3
        IRET

.org 0x180
result:   .word 0
shared:   .word 100
kbd_data: .word 66          ; 'B'
