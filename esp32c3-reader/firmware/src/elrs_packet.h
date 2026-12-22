/* The packets that an ExpressLRS 3.x transmitter sends at 250 Hz, in Wide switch mode without telemetry.
 * uid is bytes 2 to 5 of the binding UID. Portable C. */
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include "lora_track.h"

/* Tells a receiver where in the hop sequence the transmitter is. index is the place in the sequence and
 * counter the packet counter. */
void elrs_sync_packet(const uint8_t uid[4], uint8_t index, uint8_t counter, uint8_t data[LORA_BYTES]);
/* Sticks in ELRS units from 0 to 1023 (roll, pitch, throttle, yaw) and AUX1, the arm switch. The other
 * switches are sent low. */
void elrs_stick_packet(const uint8_t uid[4], uint8_t counter, const uint16_t sticks[4], bool aux1,
                       uint8_t data[LORA_BYTES]);
