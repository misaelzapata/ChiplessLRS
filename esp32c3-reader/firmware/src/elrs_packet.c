#include "elrs_packet.h"

#include <string.h>
#include "elrs_link.h"

#define CRC_POLYNOMIAL 0x2e57 /* 14 bits */
#define TYPE_STICKS    0
#define TYPE_SYNC      2
#define RATE_250HZ     6
#define HOP_PACKETS    4

/* Writes the checksum into the first and last bytes. Stick packets are keyed with their place in the hop,
 * which stands in the checksum's bits of the first byte while it is computed. */
static void sign(const uint8_t uid[4], unsigned slot, uint8_t data[LORA_BYTES]) {
    const unsigned type = data[0];
    unsigned crc = (((unsigned)uid[2] << 8 | uid[3]) ^ ELRS_OTA_VERSION) & 0x3fff;
    for (unsigned i = 0; i < LORA_BYTES - 1; i++) {
        crc ^= (i ? data[i] : type | slot << 2) << 6;
        for (unsigned bit = 0; bit < 8; bit++) crc = crc & 0x2000 ? crc << 1 ^ CRC_POLYNOMIAL : crc << 1;
        crc &= 0x3fff;
    }
    data[0] = (uint8_t)(type | crc >> 8 << 2);
    data[LORA_BYTES - 1] = (uint8_t)crc;
}

void elrs_sync_packet(const uint8_t uid[4], uint8_t index, uint8_t counter, uint8_t data[LORA_BYTES]) {
    memset(data, 0, LORA_BYTES);
    data[0] = TYPE_SYNC;
    data[1] = index;
    data[2] = counter;
    data[3] = RATE_250HZ << 4; /* telemetry off, Wide switches */
    memcpy(data + 4, uid + 1, 3);
    sign(uid, 0, data);
}

void elrs_stick_packet(const uint8_t uid[4], uint8_t counter, const uint16_t sticks[4], bool aux1,
                       uint8_t data[LORA_BYTES]) {
    memset(data, 0, LORA_BYTES);
    data[0] = TYPE_STICKS;
    uint64_t bits = 0;
    for (unsigned i = 0; i < 4; i++) bits |= (uint64_t)(sticks[i] & 1023) << 10 * i;
    for (unsigned i = 0; i < 5; i++) data[1 + i] = (uint8_t)(bits >> 8 * i);
    data[6] = aux1 ? 0x80 : 0;
    sign(uid, counter % HOP_PACKETS + 1, data);
}
