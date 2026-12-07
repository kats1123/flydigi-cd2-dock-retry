/* CD2 0.0.3.9. Each section replaces a bounded region in the stock image.
 * The linker script supplies absolute stock entry points. */
.option rvc
.option norelax
.macro part addr
 .section .p\addr,"ax",@progbits
.endm

/* Boot reserves the highest 16 bytes of SRAM for counters. */
part 7e88
 j reserve_trace

/* Replace three informational boot banners with out-of-line helpers. */
part 7d8a
 j boot_continue
reserve_trace:
 addi sp,sp,0x16c
 sw zero,0(sp)
 sw zero,4(sp)
 j boot_after_sp

part 7d74
 c.j .+0x14
count_initial_tx:
 lui t1,0x20004
 lbu t2,-16(t1)
 addi t2,t2,1
 sb t2,-16(t1)
 j uart_send

part 6ce8
 jal ra,count_initial_tx

/* Count checksum outcomes without changing the stock parser decisions. */
part 5c38
 j checked_frame
part 5b5c
 j count_rx_byte

/* Reuse the stock host TX hex-dump loop. It has no protocol side effects. */
part 70cc
 c.j .+0x26
checked_frame:
 lui t1,0x20004
 bne a5,a0,bad_sum
 lbu t2,-14(t1)
 addi t2,t2,1
 sb t2,-14(t1)
 j rx_valid
bad_sum:
 lbu t2,-12(t1)
 addi t2,t2,1
 sb t2,-12(t1)
 j rx_cleanup

/* Keep state 3 and the original ACK on retransmission. The absolute
 * transaction timer starts at the first send, and retries never reset it. */
part 6d3a
 lhu a5,-0x79c(gp)
 addi a5,a5,1
 sh a5,-0x79c(gp)
 li a4,512
 bgeu a5,a4,deadline
 li a4,16
 beq a5,a4,retry
 li a4,64
 beq a5,a4,retry
 li a4,256
 bne a5,a4,wait_done
retry:
 lui a0,0x20002
 addi a0,a0,0x519
 lbu a4,2(a0)       /* On-wire command, following 5A A5. */
 li a5,1
 bne a4,a5,wait_done
 lbu a1,-0x79e(gp)  /* Cached length includes one private ACK flag. */
 addi a1,a1,-1
 lui a4,0x20004
 lbu a5,-15(a4)
 addi a5,a5,1
 sb a5,-15(a4)
 jal ra,uart_send
wait_done:
 j task_return
/* The stock settings save has already completed at 0x7D00. */
part 7d00
 c.j saved_settings_return
resume_late:
 li a5,1
 sb a5,-0x79a(gp)
 j task_return
deadline:
 bne a5,a4,resume_late
 lui a4,0x20004
 lbu a5,-13(a4)
 addi a5,a5,1
 sb a5,-13(a4)
 j finish_timeout

/* Reuse the ACK success debug print. State 4 is already set on entry.
 * Give it its normal delay even after a late ACK. */
part 6d26
 sh zero,-0x79c(gp)
 j task_return
finish_rx_byte:
 sb t2,-11(t1)
 lbu a5,-0x7c5(gp)
 j rx_parser_continue
/* The system-clock banner is replaced by the offline transition.
 * Keep the adjacent chip-ID read and all hardware initialization. */
part 7d8a
finish_timeout:
 lui a5,0x20001
 lbu a5,0x684(a5)
 beqz a5,go_idle
 li a0,0
 jal ra,set_link
go_idle:
 j task_return
count_rx_byte:
 lui t1,0x20004
 lbu t2,-11(t1)
 addi t2,t2,1
 j finish_rx_byte

/* A reply can interrupt the timeout decision. Leave the task in state 3
 * until its next service tick so that an ACK racing the display change
 * can be consumed. The following tick does not count another timeout. */

/* Only stock status frames receive a diagnostic trailer, beyond their
 * declared length and checksum. All USB transfers already use 64 bytes. */
part 6fec
 j append_trace
part 6e6e
 sb zero,0(s0)
 j periodic_return
append_trace:
 addi a0,s1,0x5f0
 li a1,11
 bne s3,a1,dma_done
 lbu a1,2(a0)
 li a2,239
 bne a1,a2,dma_done
 li a1,0x01324443
 sw a1,16(a0)
 lui a2,0x20004
 lw a1,-16(a2)
 sw a1,20(a0)
 lhu a1,-12(a2)
 sh a1,24(a0)
 lui a2,0x20001
 lbu a1,0x630(a2)
 sb a1,26(a0)
dma_done:
 li a5,64
 j dma_after_length
