/* Runs the receiver's own code for 20 simulated seconds. The radio is off the air from second 9 to 12.
 * Usage: simulation <seed> <loss> <ghost>. The last line is SIM <outputs> <first output s> <wrong values>. */
#include "board.h"
#include "lora_track.h"

static unsigned timed_filter(const iq_piece_t *pieces, unsigned count, bool mirror, iq16_t *out, unsigned *peak) {
    for (unsigned i = 0; i < count; i++) now_us += pieces[i].count * FILTER_US;
    return channel_filter(pieces, count, mirror, out, peak);
}
static bool timed_receive(const iq16_t *x, unsigned count, unsigned peak, int32_t *start, lora_frame_t *frame) {
    now_us += count > WHOLE_SAMPLES ? DECODE_US : DECODE_PART_US;
    return lora_receive(x, count, peak, start, frame);
}
static bool timed_find(const iq16_t *x, unsigned count, unsigned peak, int32_t *start) {
    now_us += FIND_US;
    return lora_find(x, count, peak, start);
}
#define channel_filter timed_filter
#define lora_receive   timed_receive
#define lora_find      timed_find
#include "receiver_under_test.h"

int main(int argc, char **argv) {
    if (argc != 4) return 1;
    srand48(atoi(argv[1]) * 7919L);
    for (int i = 0; i < 50; i++) drand48();
    noise = 6;
    radio = (radio_t){.origin_us = -1.7e6 - 4e6 * drand48(), .clock_rate = 1 - 40e-6, .quiet_from_us = 9e6,
                      .quiet_to_us = 12e6, .loss = atof(argv[2]), .ghost = atof(argv[3]),
                      .sync_packet = -1000, .sync_slot = (unsigned)(8 * drand48())};
    elrs_hop_sequence(link_uid, radio.sequence);

    radio_t rehearsal = radio;
    uint8_t d[8];
    for (int64_t n = 0; n < 256; n++)
        if (make_packet(&rehearsal, n, d) && (d[0] & 3) == 0)
            elrs_channels(d, (uint8_t)n, TELEMETRY_RATIO, false, expected_channels);

    const char *error = rx_run(link_uid, 20);
    if (error) puts(error);
    printf("SIM %u %.1f %u\n", outputs, first_output_us / 1e6, wrong_values);
}
