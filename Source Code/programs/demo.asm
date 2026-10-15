; =====================================================================
; demo.asm - main program + interrupt service routines (ISRs)
;
; Main program : adds 1 + 2 + ... + 20 and stores the answer (210).
; Devices      : IRQ0 timer, IRQ1 keyboard, IRQ3 serial port, IRQ5 disk,
;                IRQ7 printer.
; IRQ6 is deliberately left without an ISR to show an unmapped vector.
; =====================================================================

; ---------------- Interrupt Vector Table (addresses 0x000 - 0x00F) ----
.vector 0, timer_isr        ; IRQ0  timer       (highest priority)
.vector 1, kbd_isr          ; IRQ1  keyboard
.vector 3, serial_isr       ; IRQ3  serial port
.vector 5, disk_isr         ; IRQ5  disk
.vector 7, printer_isr      ; IRQ7  printer     (lowest priority)

; ---------------- Main program --------------------------------------
.org 0x010
start:  MOVI  R0, 0         ; R0 = sum
        MOVI  R1, 1         ; R1 = i
        EI                  ; allow interrupts from now on
loop:   ADD   R0, R1        ; sum = sum + i
        ADDI  R1, 1         ; i = i + 1
        CMPI  R1, 21        ; reached 21 ?
        JNZ   loop          ; no -> repeat
        STORE R0, [result]  ; save the answer
        OUT   R0, 1         ; show the answer on output port 1
        HALT

; ---------------- Interrupt service routines ------------------------
.org 0x060
; IRQ0 - timer: count clock ticks
timer_isr:
        PUSH  R2            ; save the register this ISR uses
        LOAD  R2, [ticks]
        ADDI  R2, 1
        STORE R2, [ticks]
        POP   R2            ; restore it
        IRET

; IRQ1 - keyboard: read the key code and echo it to output port 2
kbd_isr:
        PUSH  R3
        LOAD  R3, [kbd_data]
        OUT   R3, 2
        POP   R3
        IRET

; IRQ3 - serial port: count received bytes
serial_isr:
        PUSH  R4
        LOAD  R4, [rx_count]
        ADDI  R4, 1
        STORE R4, [rx_count]
        POP   R4
        IRET

; IRQ5 - disk: a long ISR. It re-enables interrupts (EI) so that a more
; urgent device (IRQ0-IRQ4) can interrupt it -> nested interrupts.
disk_isr:
        PUSH  R5
        EI                  ; allow higher-priority interrupts to nest
        MOVI  R5, 8         ; pretend to copy 8 words from the disk buffer
disk_lp: SUBI R5, 1
        JNZ   disk_lp
        LOAD  R5, [blocks]
        ADDI  R5, 1
        STORE R5, [blocks]  ; one more block transferred
        POP   R5
        IRET

; IRQ7 - printer: count pages printed
printer_isr:
        PUSH  R6
        LOAD  R6, [pages]
        ADDI  R6, 1
        STORE R6, [pages]
        POP   R6
        IRET

; ---------------- Data ----------------------------------------------
.org 0x180
result:   .word 0           ; answer of the main program
ticks:    .word 0           ; timer ticks counted by IRQ0
kbd_data: .word 65          ; key code waiting in the keyboard buffer ('A')
rx_count: .word 0           ; bytes received by IRQ3
blocks:   .word 0           ; disk blocks transferred by IRQ5
pages:    .word 0           ; pages printed by IRQ7
