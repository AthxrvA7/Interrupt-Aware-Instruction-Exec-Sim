; =====================================================================
; software_int.asm - software interrupt (INT n) through the IVT
;
; The program asks an "operating system service" for help with INT 8.
; INT uses the same vector table and the same save/restore mechanism as a
; hardware interrupt, but it is requested by an instruction, so it works
; even when IE = 0.
; =====================================================================
.vector 8, square_service   ; INT 8 = "square R1, answer in memory"

.org 0x010
start:  MOVI  R1, 12
        INT   8             ; call the service
        LOAD  R0, [answer]  ; read the answer the service left
        STORE R0, [result]
        OUT   R0, 1
        HALT

.org 0x060
; service routine: answer = R1 * R1 by repeated addition
square_service:
        PUSH  R2
        PUSH  R3
        MOVI  R2, 0
        MOV   R3, R1
sq_lp:  ADD   R2, R1
        SUBI  R3, 1
        JNZ   sq_lp
        STORE R2, [answer]
        POP   R3
        POP   R2
        IRET

.org 0x180
result: .word 0
answer: .word 0
