# CD2 0.0.3.9 firmware notes

The addresses below are linked application addresses. The 24,052-byte stock image starts at `0x5000`.

## Stock transaction path

| Address | Observed behavior |
| --- | --- |
| `0x6E14` | Builds the periodic status request, command `0x01`, with the ACK flag set. |
| `0x6C82` | Services the communications state machine at roughly 1 ms per tick. |
| `0x6CA6–0x6CE8` | Dequeues, caches the frame, clears the pending ACK, and calls the UART sender at `0x5B06`. The zero-based on-wire command offset is 2. |
| `0x6CC6` | Exits without transmitting when the queue is empty. |
| `0x6CF0–0x6CF4` | Initializes the elapsed timer and miss counter for an ACK-required transaction. |
| `0x6D3A–0x6D94` | Waits in state 3. Each ten-tick window increments the miss counter. After five windows the link can be cleared through `0x6BEE`. The intermediate path returns without calling the sender. |
| `0x6F40–0x6F58` | Sets the ACK flag on a checksum-valid frame. Status command `0x01` updates cached controller status and can establish the link via `0x6F0C`. |
| `0x7B54` | Builds the periodic USB status message, command `0xEF`. Byte 7 carries the link flag. |

The earlier experimental jump from `0x6D94` to `0x6D8A` selected the dequeue state instead of retaining the outstanding request. In an emulator regression run with one new request queued per 1,000 ticks and all replies withheld, stock cleared the link by tick 50. The experimental build still reported connected at tick 5,100. Both sent six original frames over the full run.

## Patched transaction path

The patch keeps state 3 and calls the original UART sender with the serialized frame at `0x20002519` and the saved queue length minus its private ACK byte. It transmits only ACK-required status requests on the retry path. When the deadline expires, the stock link handler runs, and the task checks for an ACK once more on the next service call before moving on. A checksum-valid status reply arriving later still follows the original status path. The normal communications cadence and the physical controller determine wall-clock pickup and removal latency.

The prototype reuses several debug print regions to fit within the original image and reserves 16 bytes at the top of initial SRAM for counters. The debug output and timing can therefore differ from stock. The prototype retains the stock Intelligent Start and Power Display behavior. For a production fix, the same state-machine change can be applied in Flydigi's source and evaluated with confirmed full charge, Intelligent Start, power-only operation, and repeated removal and reseating.

## Diagnostics

The original 11-byte USB status message and its checksum are preserved. The 64-byte USB transfer from the candidate additionally contains:

| Zero-based byte offset | Meaning |
| --- | --- |
| 16–19 | Diagnostic marker `43 44 32 01` |
| 20 | Initial UART transmissions, including other dock traffic |
| 21 | Status request retransmissions |
| 22 | Checksum-valid UART frames |
| 23 | ACK waits that expired |
| 24 | UART frames rejected for checksum |
| 25 | Bytes delivered to the UART receive parser |
| 26 | Current dock animation mode. The capture uses 2 for charging. |

The counters are unsigned bytes and wrap at 256. The CSV lists the change in each counter between adjacent valid samples. The first sample has blank counter fields. The CSV uses relative time and omits raw HID packets. A retry and a valid frame in the same interval establish that both happened between samples. These data do not measure the exact latency or identify which specific transmission elicited a reply.

## Image SHA-256

- Stock CD2 0.0.3.9: `318051d230c8fb2b02367de2b82e340824d0bdf5618388ed5c27f5d9462b4534`
- Candidate used for the hardware trial: `b83647d8ce4520e1a08cf44785cfcdabd935b5fd7407dbc6f9551d1cdc14b8bc`

The emulator's WCH compressed instruction decoding follows the [Xwchc encoding reference](https://sourceware.org/pipermail/binutils/2025-November/145893.html).
