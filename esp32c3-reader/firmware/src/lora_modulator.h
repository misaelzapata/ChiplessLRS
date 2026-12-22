/* Turns a 250 Hz ExpressLRS packet (LoRa SF6, 812.5 kHz) into the baseband samples that the radio's
 * transmit converter takes. Portable C. */
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include "lora_track.h"

#define LORA_TX_RATE    4000000 /* samples per second */
#define LORA_TX_SAMPLES 13312   /* 42.25 symbols */
#define LORA_TX_DATA    5750    /* samples before the first one that depends on the packet */

void lora_modulator_init(void);

/* Each word holds I in bits 0 to 9 and Q in bits 10 to 19, both two's complement. `inverted` flips the
 * direction of the chirps, which the parity of the link's UID chooses. */
void lora_modulate(const uint8_t data[LORA_BYTES], bool inverted, uint32_t words[LORA_TX_SAMPLES]);
/* Rewrites only the part that depends on the packet, in words that lora_modulate filled with the same
 * direction. It takes less than half as long. */
void lora_modulate_data(const uint8_t data[LORA_BYTES], bool inverted, uint32_t words[LORA_TX_SAMPLES]);
