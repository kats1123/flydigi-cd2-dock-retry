# Flydigi CD2 dock status retry

The CD2 charging animation intermittently switched to idle RGB while a Vader 5 Pro was still seated, then returned to the charging animation about a second later. CD2 firmware 0.0.3.9 sends one status request and can clear the dock's communication flag after roughly 50 ms without a reply. Its intermediate timeout checks never resend the request.

**Requested firmware change:** retransmit the outstanding status request while keeping a fixed deadline for declaring the controller absent. During a 15-minute hardware test of this change, the dock retried 17 times, received a valid reply in every retry interval, and reported charging mode in all 900 samples.

## Hardware and symptom

| Item | Tested configuration |
| --- | --- |
| Dock | Flydigi CD2, USB VID:PID `37D7:6001`, CH32X035, firmware 0.0.3.9 |
| Controller | Flydigi Vader 5 Pro, firmware 7.1.5.4 |
| Symptom | With the controller seated and the charge animation active, the dock occasionally returned to idle RGB briefly. The controller could still show its own charging indicator. |
| Expected | The dock keeps showing charge while it can still reach the seated controller. Lifting the controller makes the dock return to idle, and reseating restores the charge display. |

To reproduce on stock, seat the controller with the charge display enabled and watch the dock's RGB. Earlier observations were more noticeable near indicated full charge. The USB status stream reports the dock's communication flag at byte 7 of command `0xEF`. A `1 → 0 → 1` sequence while the controller stays seated matches the visible drop. Keep a separate note of physical placement and the animation because the USB report samples about once per second.

## What changed

1. **Retry the same request.** Keep the serialized, ACK-required command `0x01` pending. Resend it at 16, 64 and 256 service ticks if a reply has yet to arrive.
2. **Keep one deadline.** Count elapsed service ticks from the initial send and expire at tick 512, about half a second under normal scheduling. Retries preserve the original timer and pending ACK. Other traffic stays queued.
3. **Recover after removal.** On expiry, the stock link handler clears the dock's communication flag. The normal periodic probes continue, and a later valid status reply restores the link.

Increasing the old timeout still left just one transmission. Skipping the link-clear step left the charging display active after lifting the controller. An earlier experimental jump into the transmit queue also proved unreliable because an empty queue sends nothing and a new queued ACK-required transaction resets the miss count. [State machine details and addresses](firmware-notes.md)

## Hardware result

The updater verified the flash and the CD2 rebooted into normal USB mode. A lift and reseat trial showed the dock enter idle and return to charging mode. The subsequent 15-minute seated capture on December 7, 2026 recorded:

| Measurement | Result |
| --- | ---: |
| USB status samples in charging mode | 900 of 900 |
| Maximum time between reports | 1.007 s |
| Retry transmissions | 17 |
| Retry intervals containing a valid reply | 17 of 17 |
| Transactions that expired | 0 |
| UART frames rejected for checksum | 0 |

The USB samples establish the reported link and display state at each sample, and the firmware counters capture retries and expirations between samples. They cannot resolve exact UART response timing. Charging current, operation at confirmed full charge, and the reason some first attempts went unanswered remain open. The hardware sample consists of one dock/controller pair. [15-minute capture summary](data/seated-15-minute.csv)

## Reproduce the build and tests

The patch source and tools are included. Obtain the exact stock `CH32x035_For_CD2_Ver0.0.3.9.bin` image from Flydigi. The builder checks its SHA-256 and preserves the original image size. Both the stock and resulting binaries are generated or supplied locally.

```sh
python -m pip install -r requirements.txt
python build.py CH32x035_For_CD2_Ver0.0.3.9.bin cd2-candidate.bin --zig zig --linker ld.lld
python verify.py cd2-candidate.bin
python capture.py trial.jsonl --seconds 900
```

The build was verified with Zig 0.17.1 and LLD 23.1.5. The emulator runs the stock queue, parser and report generation alongside the patched RISC-V code. It stubs the physical UART and USB hardware. The capture script reads the connected CD2's USB reports without sending commands. [Firmware notes and image hashes](firmware-notes.md)
