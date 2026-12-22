#include "lora_modulator.h"

#include <math.h>

/* Time is counted in 64ths of a chip. A chip lasts 4000000 / 812500 samples, so a sample is exactly 13. */
#define SAMPLE_UNITS   13
#define CHIP_UNITS     64
#define SYMBOL_UNITS   (64 * CHIP_UNITS)
/* Phase turns by this, out of 2^32 per sample, for each unit of frequency: 812500 / 4096 Hz. */
#define PHASE_PER_UNIT (13 * 16384)

#define PREAMBLE     14
#define SYNC_FIRST   8
#define SYNC_SECOND  16
#define DOWNCHIRPS   16 /* symbol where they begin */
#define DATA_START   (18 * SYMBOL_UNITS + SYMBOL_UNITS / 4)
#define DATA_SYMBOLS 22
#define SYMBOL_BITS  6
#define AMPLITUDE    400 /* of 511 */
#define TABLE_BITS   10
#define TABLE_SIZE   (1u << TABLE_BITS)

/* Codeword of each nibble: the nibble, lowest bit first, and four parity bits. */
static const uint8_t codewords[16] = {0x00, 0xd1, 0x72, 0xa3, 0xb4, 0x65, 0xc6, 0x17,
                                      0xe8, 0x39, 0x9a, 0x4b, 0x5c, 0x8d, 0x2e, 0xff};
static const uint8_t whitening[LORA_BYTES] = {0xff, 0xfe, 0xfc, 0xf8, 0xf0, 0xe1, 0xc2, 0x85};

static int16_t sine[TABLE_SIZE];

void lora_modulator_init(void) {
    for (unsigned i = 0; i < TABLE_SIZE; i++)
        sine[i] = (int16_t)lrintf(AMPLITUDE * sinf(6.2831853f * (float)i / TABLE_SIZE));
}

/* The chip shift of each data symbol: coding, interleaving and Gray mapping. */
static void encode(const uint8_t data[LORA_BYTES], uint8_t shifts[DATA_SYMBOLS]) {
    uint8_t bits[DATA_SYMBOLS * SYMBOL_BITS] = {0};
    for (unsigned nibble = 0; nibble < 2 * LORA_BYTES; nibble++) {
        const unsigned byte = data[nibble / 2] ^ whitening[nibble / 2];
        const unsigned word = codewords[byte >> (nibble & 1 ? 4 : 0) & 15];
        for (unsigned bit = 0; bit < 8; bit++) bits[nibble + 2 * LORA_BYTES * bit] = word >> bit & 1;
    }
    for (unsigned i = 0; i < DATA_SYMBOLS; i++) {
        unsigned gray = 0;
        for (unsigned bit = 0; bit < SYMBOL_BITS; bit++) gray |= (unsigned)bits[SYMBOL_BITS * i + bit] << bit;
        unsigned value = gray;
        while (gray >>= 1) value ^= gray;
        shifts[i] = (uint8_t)((value + 1) % 64);
    }
}

/* Frequency at a time, from -SYMBOL_UNITS / 2 to SYMBOL_UNITS / 2. */
static int32_t frequency(uint32_t time, const uint8_t shifts[DATA_SYMBOLS]) {
    if (time >= DOWNCHIRPS * SYMBOL_UNITS && time < DATA_START)
        return SYMBOL_UNITS / 2 - (int32_t)(time % SYMBOL_UNITS);
    if (time >= DATA_START) time -= SYMBOL_UNITS / 4; /* the last downchirp is a quarter long */
    const unsigned symbol = time / SYMBOL_UNITS;
    const unsigned shift = symbol < PREAMBLE ? 0
                           : symbol == PREAMBLE ? SYNC_FIRST
                           : symbol == PREAMBLE + 1 ? SYNC_SECOND
                           : symbol < DOWNCHIRPS + 4 ? 1
                                                     : shifts[symbol - DOWNCHIRPS - 4];
    return (int32_t)((time + shift * CHIP_UNITS) % SYMBOL_UNITS) - SYMBOL_UNITS / 2;
}

/* Writes the samples from `from` on, starting from the phase that the earlier ones add up to. */
static void synthesize(const uint8_t shifts[DATA_SYMBOLS], bool inverted, unsigned from, uint32_t phase,
                       uint32_t *words) {
    for (unsigned n = from; n < LORA_TX_SAMPLES; n++) {
        phase += (uint32_t)(frequency(n * SAMPLE_UNITS, shifts) * PHASE_PER_UNIT);
        const unsigned at = phase >> (32 - TABLE_BITS);
        const int i = sine[(at + TABLE_SIZE / 4) % TABLE_SIZE];
        const int q = inverted ? -sine[at] : sine[at];
        words[n] = ((uint32_t)i & 1023) | ((uint32_t)q & 1023) << 10;
    }
}

void lora_modulate(const uint8_t data[LORA_BYTES], bool inverted, uint32_t words[LORA_TX_SAMPLES]) {
    uint8_t shifts[DATA_SYMBOLS];
    encode(data, shifts);
    synthesize(shifts, inverted, 0, 0, words);
}

void lora_modulate_data(const uint8_t data[LORA_BYTES], bool inverted, uint32_t words[LORA_TX_SAMPLES]) {
    static uint32_t phase_at_data; /* the same for every packet */
    static bool known;
    uint8_t shifts[DATA_SYMBOLS];
    encode(data, shifts);
    if (!known) {
        for (unsigned n = 0; n < LORA_TX_DATA; n++)
            phase_at_data += (uint32_t)(frequency(n * SAMPLE_UNITS, shifts) * PHASE_PER_UNIT);
        known = true;
    }
    synthesize(shifts, inverted, LORA_TX_DATA, phase_at_data, words);
}
