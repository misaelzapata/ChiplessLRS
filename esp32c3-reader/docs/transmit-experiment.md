# ESP32-C3 transmit experiment — status

This is a work-in-progress snapshot of an attempt to make the ESP32-C3 **transmit**
2.4 GHz ExpressLRS LoRa, not only receive it. The receiver described in the main
[README](../README.md) works; this document covers the much harder transmit side,
which is **not yet working** end to end.

## Goal

Drive the ESP32-C3's Wi-Fi radio as a software-defined transmitter so it can act as
an ExpressLRS transmitter (to command a drone), and, as a simpler first target, form
a 2.4 GHz LoRa link between two ESP32-C3 boards.

## Method

The chip has no LoRa transmitter. As with the receiver, the work uses the Wi-Fi
radio directly: computed I/Q samples are written to the radio's transmit converter,
the approach of [ESP32-DATV](https://github.com/SP8ESA/ESP32-DATV). The LoRa waveform
is generated in software.

## What works

- **LoRa SF6, 812.5 kHz modulator** (`firmware/src/lora_modulator.c`): builds the full
  chirp waveform of a packet — preamble, sync, down-chirps and Gray/Hamming/interleaved
  data symbols — at 4 MS/s. In simulation the firmware receiver decodes what it modulates
  (`tests/firmware/modulator.c`).
- **ExpressLRS packet builder** (`firmware/src/elrs_packet.c`): sync and stick packets
  with the real 14-bit CRC keyed to the stored link. Verified against the receiver's own
  checker (`tests/firmware/packets.c`).
- **Transmit commands** (`firmware/src/elrs_transmitter.h`):
  - `ELRSTX <s> [flip]` — transmit the stored link with frequency hopping (sync + sticks).
  - `ELRSTXFIXED <s> [ch] [flip]` — stay on one channel, repeat a sync packet.
  - `ELRSTXRAW <s> <16 hex>` — transmit 8 known bytes, no checksum, for PHY testing.
  - `ELRSTXTONE <s> [ch]` — bring up the PA and hold a continuous carrier.
- **Confirmed over the air**, measured with a second ESP32-C3 running the SDR firmware and
  with a BETAFPV AIR65 flight controller read over USB (Betaflight MSP):
  - The PA radiates. `ELRSTXTONE` produces a strong, stable carrier at the tuned frequency
    (40–55 dB above the noise floor at a few cm).
  - Modulated transmission produces LoRa-like chirp energy at the right frequency; the
    sample loop runs at exactly 4.00 MS/s (measured: 40.0 CPU cycles per sample).

## What does not work yet

- **No receiver locks onto the transmitted packets.** Neither the firmware's own decoder
  (on a second C3 used as an SDR) nor a real ExpressLRS receiver (the AIR65, SX1280-class)
  recovers the packets. With the C3 transmitting the stored link, the AIR65's channels
  stayed at their failsafe values; a swept roll stick did not move them.

## Findings and diagnosis

- The emission path currently writes each sample to a held DAC register paced by the CPU
  (the ESP32-DATV method). It runs at the correct rate, but the modulated waveform is not
  clean or correct enough for a receiver to decode. On a spectrum capture the chirps are
  visible, but only in the conjugate ("mirror") sideband, which points at an I/Q convention
  or waveform-fidelity problem still to be resolved.
- The two prior-art software LoRa transmitters that do work on these chips
  ([esp32-bare-lora](https://github.com/offcats/esp32-bare-lora) and
  [esp32-iq-tx](https://github.com/whstudio123/esp32-iq-tx), both ESP32-S3) emit the whole
  precomputed waveform from the radio's SRAM, played back by a **hardware DAC clock** with
  no CPU jitter — not sample-by-sample from the CPU. That is the clean path to adopt.
- But hardware SRAM playback only holds roughly 0.4–2 ms of waveform, while a full 42-symbol
  ExpressLRS SF6 packet lasts ~3.3 ms. A full packet does not fit at a hardware sample rate,
  which is likely why ExpressLRS-compatible transmit has not been done on these chips, and why
  the CPU-paced method was used here despite its fidelity problems.
- **No prior-art project interoperates with a real Semtech/SX1280 receiver.** They are all
  board-to-board links using a simplified chirp-spread-spectrum PHY (no Gray coding, no Hamming
  FEC, no interleaving, no real LoRa framing). A real drone receiver would reject their signal.
  This project's modulator does implement the real ExpressLRS coding, so it is closer to
  interop, but the emission must first be made decodable at all.

## Next steps

1. Implement hardware SRAM playback (`firmware/src/lora_playback.h`, started) with a shortened
   packet that fits the radio memory, and confirm a second C3 decodes it — a C3-to-C3 LoRa link.
2. Resolve the waveform-fidelity / sideband problem revealed by the capture.
3. Address the buffer-size limit so a full-length ExpressLRS packet can be transmitted, which is
   what a real drone receiver needs.

## Test instrumentation

Measurements used a second ESP32-C3 flashed with the SDR firmware as a spectrum analyser and
packet decoder, and the AIR65's Betaflight MSP interface over USB to read RSSI, link flags and
RC channels. The ad-hoc measurement scripts are not part of the repository.
