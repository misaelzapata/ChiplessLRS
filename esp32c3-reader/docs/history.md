# How this was built

This folder started as a question: can an ESP32-C3 — a chip with no LoRa hardware — read an ExpressLRS
(ELRS) radio by using its Wi-Fi receiver as a software-defined radio? The answer turned out to be yes,
and this document records the steps, in order, with what each one found.

## 1. The base: ESP-SDR

[ESP-SDR](https://espargos.net/espsdr/) is the upstream project this folder is a fork of. It uses the
Wi-Fi radio built into ESP32 chips to record raw I/Q samples, and already had an ESP32-S3 receiver for
ELRS. The S3 has more RAM and a faster sampling path than the C3, which is why the original receiver
targeted it.

## 2. Porting the receiver to the ESP32-C3

The C3's radio can record the same way the S3's can, with less memory to work in. The signal path
(record, filter, find the LoRa preamble, decode) was rebuilt around the C3's constraints:

- A 2 ms recording, either 16 MS/s over the whole 16 MHz band or 2 MS/s on one channel.
- A C decoder for LoRa SF6 at 812.5 kHz bandwidth, ported from the S3 code with a shorter preamble
  requirement so it still decodes from a recording that starts mid-packet.
- Measured on the real chip: a lock takes 1 to 5 seconds, readings arrive 78 to 82 times a second, and
  99% of expected packets are received.

## 3. Reading the radio from a computer

Before the C3 could decode on its own, the first working version sent its raw recordings to a computer
over USB, which did the decoding:

1. The board records.
2. A C decoder (compiled for the computer, not the chip) finds the LoRa packet in the recording.
3. The first packets give the checksum key, which narrows the possible hop sequences to one, with no
   binding phrase needed.
4. The computer asks the board for one channel at a time, just ahead of the radio's next transmission,
   and corrects the drift between the two clocks with every packet received.
5. Switches are told apart because each one repeats on a fixed schedule across a 16-packet cycle.

This mode still exists (`elrs_bench.app`, without `--standalone`) and needs no pairing, since the
computer learns the link itself from the packets it sees.

## 4. A small app to see it working

A Python/pygame window was built to show, side by side: both sticks, the four channel values, the
switches, a 10-second chart, the spectrogram of the last recording, the decoded bits of the latest
packet by field, and a simple simulated drone that responds to the sticks — arm it with SA and the
throttle down, then fly it. None of this needs real hardware to test: `tests/` simulate the radio in
software.

A short demo video and clips of the sticks, the switches and the raw packets, all received from a real
BETAFPV LiteRadio 3, are in `docs/` and linked from the main README.

## 5. Decoding on the C3 itself

The second mode moved the decoding onto the board: once it has learned a link (see pairing below), it
waits on the channel the radio returns to every 1.28 seconds, tries the few places in the hop sequence
that use that channel, and then records, decodes and hops roughly 80 times a second without any
computer involved. It drives servo PWM on six pins and a CRSF output for a flight controller.

Fixing this mode to work smoothly took three separate problems, found by watching it run:

- **The app lagged behind by about 0.4 seconds.** The board was only sending data once per receive
  cycle, with up to 75 bytes queued and a 63-byte limit per send. Pumping the output queue several times
  a cycle fixed it; the app now runs at about 60 fps with roughly 2 ms of added delay.
- **It froze for about 10 seconds when several sticks moved at once.** The clock was being reset by the
  one packet per 64 that arrives late, right after the radio's telemetry slot. Limiting how large a
  single correction the clock can accept, while still letting it learn the overall pace, fixed this; it
  held through 35 seconds of continuous stick movement with no pauses in testing.
- **The board restarted when two servos were plugged into it.** The reset reason was a brownout, not a
  software bug: two small servos pulled the board's own 5 V supply low enough to reset it. One servo
  works fine; two need their own 5 V supply with a ground shared with the board's. The app now shows a
  low-voltage message when this happens instead of just going quiet.

## 6. Pairing by listening, from the board's own button

Originally, pairing with a radio meant running a script on the computer first. It was then moved onto
the board itself, started by pressing its BOOT button (or the P key in the app window), with no need for
the radio's binding phrase:

1. Wait on the sync channel until any packet from it is heard — the board doesn't yet know which
   direction its chirps go, so it tries both.
2. Record every packet at the next several visits to that channel, until one of them is a sync packet.
   A sync packet reveals part of the radio's UID directly.
3. From there, follow the hop sequence and keep only the UID candidates whose predicted channels keep
   matching what is actually heard, until one is left.

This was tested in simulation against a radio with an unknown, randomly chosen UID: 46 runs, both with
and without simulated packet loss, always ended with the correct UID and no wrong values along the way.
On the real board it flashes, starts, keeps whatever link it already had stored, and searches steadily
without crashing. An end-to-end pairing with a real radio that was actually on had not been run as of
this writing — the logic is well-tested against the simulation, not yet confirmed against real RF noise
and clock drift.

## 7. A separate, private project: driving the drone from a computer

A different repository, `drone-pc-control` (private, not this one), lets a computer move the drone's
sticks directly over USB — without a radio, with a battery connected. It has its own tests and has not
yet been tried on the real drone; that needs the user's explicit go-ahead, with the propellers off.

## 8. What was tried and set aside: transmitting

Whether the C3 could also transmit — not just receive — to the drone's radio link was investigated
briefly: looking at what the chip's radio library offers for keying its transmitter, and a couple of
early hardware experiments. Nothing usable came of it, and the investigation was not continued.

## 9. Sent upstream

The computer-reading mode, with its app and demo videos, was offered back to the original ESP-SDR
project as a pull request (`HoarderSam/ChiplessLRS#1`). It is open and unmerged as of this writing.
