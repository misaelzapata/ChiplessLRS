/* Builds transmit packets and reads them back as a receiver does. Prints the number of failures. */
#include <stdio.h>
#include <string.h>
#include "elrs_identify.h"
#include "elrs_link.h"
#include "elrs_packet.h"

int main(void) {
    static const uint8_t uid[4] = {0x12, 0x34, 0x56, 0x79}; /* invented */
    static const uint16_t sticks[4] = {512, 700, 0, 300};
    unsigned failures = 0;
    for (unsigned counter = 0; counter < 256; counter++) {
        uint8_t data[LORA_BYTES], found[4] = {0};
        elrs_stick_packet(uid, (uint8_t)counter, sticks, false, data);
        failures += elrs_check(data, uid, 4) != (int)(counter % 4 + 1);
        uint16_t us[ELRS_CHANNELS] = {0};
        elrs_channels(data, (uint8_t)counter, 1, false, us);
        failures += us[2] != 988 || us[4] != 1000 || us[0] < 1499 || us[0] > 1501;
        elrs_sync_packet(uid, 160, (uint8_t)counter, data);
        failures += elrs_check(data, uid, 4) != 0 || data[6] != uid[3];
        failures += !elrs_identify_sync(data, uid[3] & 1, found) || memcmp(found + 1, uid + 1, 3);
    }
    printf("%u\n", failures);
}
