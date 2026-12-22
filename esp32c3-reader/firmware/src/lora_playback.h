/* Generates a shortened LoRa SF6 (812.5 kHz) packet at a hardware sample rate, for the radio's DAC
 * replay engine to play back on its own clock. This is the clean, jitter-free path the working
 * ESP32-S3 LoRa transmitters use; it only holds a trimmed packet, because a full 42-symbol ExpressLRS
 * packet does not fit in the radio memory at a hardware sample rate. Portable C. */
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include "lora_track.h"

#define PLAY_RATE     16000000 /* samples per second, the slowest hardware DAC rate */
#define PLAY_PREAMBLE 6        /* upchirps, fewer than a full packet to fit in memory */
#define PLAY_DATA     22       /* data symbols: the whole 8-byte payload, coded */
/* Preamble + 2 sync + 2.25 downchirp + 2 reference + data symbols, times the samples per symbol. */
#define PLAY_SYMBOLS  (PLAY_PREAMBLE + 2 + 2 + PLAY_DATA)
#define PLAY_QUARTERS (4 * (PLAY_PREAMBLE + 2) + 9 + 8 + 4 * PLAY_DATA) /* symbol quarters, incl. 2.25 down */
#define PLAY_SAMPLES  ((PLAY_QUARTERS * (PLAY_RATE / 10000) * 64 / 812500 + 39) / 40 * 10)

void lora_playback_init(void);
/* Fills `words` with the trimmed packet. Returns the number of samples written (at most PLAY_SAMPLES).
 * Each word holds I in bits 0 to 9 and Q in bits 10 to 19, two's complement. */
unsigned lora_playback_build(const uint8_t data[LORA_BYTES], bool inverted, uint32_t *words);
