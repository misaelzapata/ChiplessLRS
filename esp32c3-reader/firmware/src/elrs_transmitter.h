/* ELRSTX <seconds> [flip]: act as a 250 Hz ExpressLRS transmitter for the stored link, to find out whether
 * a receiver accepts it. It sends idle controls only: sticks centered, throttle low, AUX1 (arm) off.
 * ELRSTXFIXED <seconds> [channel] [flip]: stay on one channel (the sync channel by default) and repeat
 * the same sync packet, with no hop or packet-building timing involved, to check whether a receiver
 * hears anything from the transmitter at all. Included by receiver.c after elrs_receiver.h.
 *
 * Switch the real transmitter off. `flip` reverses the chirps. Any input ends the run. Reply:
 *   TXEND <sent> <syncs sent> <hops> <longest retune us> <longest modulation us>
 *   TXFIXEND <sent>
 *
 * The waveform is computed before each packet, so only some of the packet times are used.
 *
 * The transmit converter is used as a register that the CPU writes at the sample rate, the method of
 * https://github.com/SP8ESA/ESP32-DATV. It takes the upper half of the reserved radio memory, and the
 * waveform is kept in the lower half. */
#include "elrs_link.h"
#include "elrs_packet.h"
#include "lora_modulator.h"

#define TX_WORDS        LONG_LOWER /* 16384 words, unused while transmitting */
#define TX_DAC          LONG_UPPER /* the word that the converter holds */
#define TX_DAC_CONTROL  0x60033d64u
#define TX_DAC_RUN      (0x80000u | 1u)
/* The three numerically-controlled oscillators that make the vendor tone. Clearing their enable bit lets
 * the DAC play the samples instead; otherwise the receiver hears the tone, not the waveform. */
#define TX_NCO_A        0x60006040u
#define TX_NCO_B        0x60006044u
#define TX_NCO_C        0x6000604cu
#define TX_NCO_ENABLE   (1u << 18)
#define TX_CYCLES       (CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ * 1000000 / LORA_TX_RATE)
#define TX_PACKET_US    4000
#define TX_FIRST_MHZ    2400u /* channel n is 2400.4 + n MHz */
#define TX_OFFSET_KHZ   400
#define TX_READY_US     1600 /* to compute a waveform */
#define TX_HOP_US       1000 /* to change channel */
#define TX_THROTTLE_LOW 0
#define TX_CENTER       512

extern void **g_phyFuns;
extern void txcal_work_mode(void);
/* Vendor PHY certification-test call (esp_phy_cert_test.h): brings up the transmit PA on a Wi-Fi
 * channel and emits a continuous tone. Used only by ELRSTXTONE to check that the path radiates. */
extern void esp_phy_wifi_tx_tone(uint32_t start, uint32_t channel, uint32_t backoff_qdb);
/* C3 ROM radio-bring-up calls, used to turn the transmit PA on without a tone (the ESP32-DATV path).
 * Starting the tone instead leaves a carrier the C3's unknown oscillator registers could not silence. */
extern void rom_pbus_debugmode(void);
extern void rom_pbus_xpd_tx_on(unsigned, unsigned);
extern void rom_set_txclk_en(unsigned);
extern void rom_dac_rate_set(unsigned);

#define TX_TONE_BACKOFF 0 /* quarter-dB below the vendor maximum; 0 is the strongest */

/* The Wi-Fi channel (1 to 14) whose centre is nearest an ELRS channel, for the PA bring-up. */
static unsigned tx_wifi_channel(unsigned elrs_channel) {
    const int mhz = (int)TX_FIRST_MHZ + (int)elrs_channel; /* about 2400.4 + n */
    int channel = (mhz - 2412 + 2) / 5 + 1;
    if (channel < 1) channel = 1;
    if (channel > 13) channel = 13;
    return (unsigned)channel;
}

_Static_assert(LORA_TX_SAMPLES <= LONG_PAIRS, "the waveform must fit in the lower half");

static void tx_force(bool on) {
    ((void (*)(int))g_phyFuns[50])(on);
}

/* Turn the transmit PA on at the exact ELRS channel, without a tone. phy_set_freq places the LO; the
 * ROM calls put the radio in transmit (PA on, TX clock on, RX clock off) the way ESP32-DATV does. */
static void tx_tune(unsigned channel) {
    phy_set_freq(TX_FIRST_MHZ + channel, TX_OFFSET_KHZ);
    rom_pbus_debugmode();
    rom_set_txclk_en(1);
    rom_dac_rate_set(1);
    rom_pbus_xpd_tx_on(0, 128);
    rom_set_rxclk_en(0);
}

/* Hands the upper half of the radio memory to the transmit converter and forces the PHY into transmit,
 * so the samples the CPU writes to the held word go out. Returns the owner to restore. */
static uint32_t tx_on(void) {
    const uint32_t owner = REG_READ(SRAM_OWNER_REG);
    TX_DAC[0] = 0;
    tx_force(true);
    REG_WRITE(SRAM_OWNER_REG, (owner & ~7u) | 2u | 8u);
    __asm__ volatile("fence rw,rw" ::: "memory");
    REG_WRITE(TX_DAC_CONTROL, REG_READ(TX_DAC_CONTROL) & ~(1u << 31));
    REG_WRITE(TX_DAC_CONTROL, TX_DAC_RUN);
    REG_WRITE(TX_DAC_CONTROL, TX_DAC_RUN | 1u << 31);
    return owner;
}

static void tx_off(uint32_t owner) {
    REG_WRITE(TX_DAC_CONTROL, REG_READ(TX_DAC_CONTROL) & ~(1u << 31));
    TX_DAC[0] = 0;
    tx_force(false);
    rom_pbus_xpd_tx_off();
    rom_set_txclk_en(0);
    REG_WRITE(SRAM_OWNER_REG, owner);
    __asm__ volatile("fence rw,rw" ::: "memory");
}

static volatile uint32_t tx_span_cycles; /* CPU cycles the last sample loop took, to check the real rate */

static void IRAM_ATTR tx_send(const uint32_t *words, int64_t when_us) {
    const unsigned irq = portSET_INTERRUPT_MASK_FROM_ISR();
    while (esp_timer_get_time() < when_us) {}
    volatile uint32_t *const dac = TX_DAC;
    const uint32_t began = esp_cpu_get_cycle_count();
    uint32_t next = began;
    for (unsigned n = 0; n < LORA_TX_SAMPLES; n++, next += TX_CYCLES) {
        while ((int32_t)(esp_cpu_get_cycle_count() - next) < 0) {}
        *dac = words[n];
    }
    tx_span_cycles = esp_cpu_get_cycle_count() - began;
    *dac = 0;
    portCLEAR_INTERRUPT_MASK_FROM_ISR(irq);
}

static void tx_run(const uint8_t uid[4], unsigned seconds, bool flip) {
    static uint8_t sequence[ELRS_HOPS];
    /* Roll sweeps as a slow triangle so a linked receiver's channel 1 is seen to follow it, telling a
     * real link apart from the receiver's failsafe (which also centres the sticks). */
    uint16_t idle[4] = {TX_CENTER, TX_CENTER, TX_THROTTLE_LOW, TX_CENTER};
    elrs_hop_sequence(uid, sequence);
    const bool inverted = (uid[3] & 1) != flip;
    unsigned sent = 0, syncs = 0, hops = 0, retune_us = 0, modulate_us = 0;
    uint8_t data[LORA_BYTES] = {0};
    lora_modulator_init();
    lora_modulate(data, inverted, TX_WORDS);

    prepare_rx(); /* calibrates the radio */
    elrs_rx_t *rx = &elrs_rx; /* only for its watchdog */
    rx_watchdog(rx, true);
    const uint32_t owner = REG_READ(SRAM_OWNER_REG);
    int tuned = -1;
    const int64_t start = esp_timer_get_time() + 20000, end = start + (int64_t)seconds * 1000000;
    int64_t n = -1;
    while (!burst_serial_stop_requested()) {
        /* The first packet time that leaves room to change channel and compute the waveform. */
        const int64_t now = esp_timer_get_time();
        int64_t next = (now + TX_READY_US - start) / TX_PACKET_US + 1;
        if (next <= n) next = n + 1;
        if (tuned != sequence[next / 4 % ELRS_HOPS] &&
            start + next * TX_PACKET_US < now + TX_READY_US + TX_HOP_US)
            next++;
        n = next;
        const int64_t when = start + n * TX_PACKET_US;
        if (when >= end) break;
        const uint8_t counter = (uint8_t)n, index = (uint8_t)(n / 4 % ELRS_HOPS), channel = sequence[index];
        if (tuned != channel) {
            const int64_t began = esp_timer_get_time();
            if (tuned >= 0) tx_off(owner);
            tx_tune(channel);
            (void)tx_on();
            tuned = channel;
            hops++;
            const unsigned took = (unsigned)(esp_timer_get_time() - began);
            if (took > retune_us) retune_us = took;
        }
        const bool sync = channel == ELRS_SYNC_CHANNEL;
        if (sync)
            elrs_sync_packet(uid, index, counter, data);
        else {
            const unsigned phase = (unsigned)(n % 1000); /* about 4 s per sweep at 250 Hz */
            idle[0] = (uint16_t)(phase < 500 ? phase * 2 : (1000 - phase) * 2); /* roll 0..1000..0 */
            elrs_stick_packet(uid, counter, idle, false, data);
        }
        const int64_t began = esp_timer_get_time();
        lora_modulate_data(data, inverted, TX_WORDS);
        const unsigned took = (unsigned)(esp_timer_get_time() - began);
        if (took > modulate_us) modulate_us = took;
        wdt_hal_write_protect_disable(&rx->watchdog);
        wdt_hal_feed(&rx->watchdog);
        wdt_hal_write_protect_enable(&rx->watchdog);
        if (esp_timer_get_time() >= when) continue; /* too late */
        tx_send(TX_WORDS, when);
        sent++;
        syncs += sync;
    }
    if (tuned >= 0) tx_off(owner);
    txcal_work_mode();
    rx_watchdog(rx, false);
    rx_ready = false;
    prepare_rx();
    char line[96];
    snprintf(line, sizeof(line), "TXEND %u %u %u %u %u\n", sent, syncs, hops, retune_us, modulate_us);
    reply(line);
}

/* Stays on one channel and repeats the same sync packet, to find out whether anything a receiver can
 * hear comes out of the transmitter at all, with no channel-change or packet-building timing involved.
 * Defaults to the sync channel, which is also where a disconnected ELRS 3.x receiver listens for the
 * 250 Hz rate while scanning. Reply: TXFIXEND <sent>. */
static void tx_fixed_run(const uint8_t uid[4], unsigned seconds, unsigned channel, bool flip) {
    const bool inverted = (uid[3] & 1) != flip;
    uint8_t data[LORA_BYTES];
    elrs_sync_packet(uid, 0, 0, data);
    lora_modulator_init();
    lora_modulate(data, inverted, TX_WORDS);

    prepare_rx(); /* calibrates the radio */
    elrs_rx_t *rx = &elrs_rx; /* only for its watchdog */
    rx_watchdog(rx, true);
    const uint32_t owner = REG_READ(SRAM_OWNER_REG);
    tx_tune(channel);
    (void)tx_on();
    unsigned sent = 0;
    const int64_t end = esp_timer_get_time() + (int64_t)seconds * 1000000;
    while (!burst_serial_stop_requested() && esp_timer_get_time() < end) {
        wdt_hal_write_protect_disable(&rx->watchdog);
        wdt_hal_feed(&rx->watchdog);
        wdt_hal_write_protect_enable(&rx->watchdog);
        tx_send(TX_WORDS, esp_timer_get_time() + 100);
        sent++;
    }
    tx_off(owner);
    rx_watchdog(rx, false);
    rx_ready = false;
    prepare_rx();
    char line[64];
    snprintf(line, sizeof(line), "TXFIXEND %u cycles %u for %u\n", sent, (unsigned)tx_span_cycles,
             (unsigned)LORA_TX_SAMPLES);
    reply(line);
}

/* ELRSTXRAW <seconds> <16 hex digits>: repeat the given 8 bytes exactly, with no checksum computed, to
 * check the PHY layer against a known payload instead of the secret stored link. */
static void tx_raw_run(const uint8_t data[LORA_BYTES], unsigned seconds) {
    lora_modulator_init();
    lora_modulate(data, false, TX_WORDS);
    prepare_rx();
    elrs_rx_t *rx = &elrs_rx;
    rx_watchdog(rx, true);
    const uint32_t owner = REG_READ(SRAM_OWNER_REG);
    tx_tune(ELRS_SYNC_CHANNEL);
    (void)tx_on();
    unsigned sent = 0;
    const int64_t end = esp_timer_get_time() + (int64_t)seconds * 1000000;
    while (!burst_serial_stop_requested() && esp_timer_get_time() < end) {
        wdt_hal_write_protect_disable(&rx->watchdog);
        wdt_hal_feed(&rx->watchdog);
        wdt_hal_write_protect_enable(&rx->watchdog);
        tx_send(TX_WORDS, esp_timer_get_time() + 100);
        sent++;
    }
    tx_off(owner);
    rx_watchdog(rx, false);
    rx_ready = false;
    prepare_rx();
    char line[64];
    snprintf(line, sizeof(line), "TXFIXEND %u cycles %u for %u\n", sent, (unsigned)tx_span_cycles,
             (unsigned)LORA_TX_SAMPLES);
    reply(line);
}

/* ELRSTXTONE <seconds> [channel]: bring up the transmit PA with the vendor tone call and hold a
 * continuous carrier, to check whether the transmit path radiates at all. No modulation, no DAC. */
static void tx_tone_run(unsigned seconds, unsigned channel) {
    prepare_rx(); /* calibrates the radio */
    lo_move(TX_FIRST_MHZ + channel, TX_OFFSET_KHZ);
    elrs_rx_t *rx = &elrs_rx;
    rx_watchdog(rx, true);
    esp_phy_wifi_tx_tone(1, tx_wifi_channel(channel), TX_TONE_BACKOFF);
    const int64_t end = esp_timer_get_time() + (int64_t)seconds * 1000000;
    while (!burst_serial_stop_requested() && esp_timer_get_time() < end) {
        wdt_hal_write_protect_disable(&rx->watchdog);
        wdt_hal_feed(&rx->watchdog);
        wdt_hal_write_protect_enable(&rx->watchdog);
        esp_rom_delay_us(2000);
    }
    esp_phy_wifi_tx_tone(0, tx_wifi_channel(channel), TX_TONE_BACKOFF);
    rx_watchdog(rx, false);
    rx_ready = false;
    prepare_rx();
    reply("TXTONEEND\n");
}

static bool elrs_transmitter_tone_command(const char *line) {
    if (strncmp(line, "ELRSTXTONE ", 11)) return false;
    unsigned seconds, channel = ELRS_SYNC_CHANNEL;
    char extra;
    const int fields = sscanf(line + 11, "%u %u %c", &seconds, &channel, &extra);
    if (fields < 1 || fields > 2 || seconds < 1 || seconds > 600 || channel >= ELRS_HOPS)
        reply("ERR args\n");
    else
        tx_tone_run(seconds, channel);
    return true;
}

static bool elrs_transmitter_raw_command(const char *line) {
    if (strncmp(line, "ELRSTXRAW ", 10)) return false;
    unsigned seconds;
    char hex[17], extra;
    uint8_t data[LORA_BYTES];
    if (sscanf(line + 10, "%u %16s %c", &seconds, hex, &extra) != 2 || seconds < 1 || seconds > 600 ||
        strlen(hex) != 16) {
        reply("ERR args\n");
        return true;
    }
    for (unsigned i = 0; i < LORA_BYTES; i++) {
        unsigned byte;
        if (sscanf(hex + 2 * i, "%2x", &byte) != 1) {
            reply("ERR args\n");
            return true;
        }
        data[i] = (uint8_t)byte;
    }
    tx_raw_run(data, seconds);
    return true;
}

static bool elrs_transmitter_command(const char *line) {
    if (elrs_transmitter_tone_command(line)) return true;
    if (elrs_transmitter_raw_command(line)) return true;
    const bool fixed = !strncmp(line, "ELRSTXFIXED ", 12);
    if (!fixed && strncmp(line, "ELRSTX ", 7)) return false;
    unsigned seconds, flip = 0, channel = ELRS_SYNC_CHANNEL;
    char extra;
    uint8_t uid[4];
    const int fields = fixed ? sscanf(line + 12, "%u %u %u %c", &seconds, &channel, &flip, &extra)
                             : sscanf(line + 7, "%u %u %c", &seconds, &flip, &extra);
    const int most = fixed ? 3 : 2;
    if (fields < 1 || fields > most || seconds < 1 || seconds > 600 || flip > 1 || channel >= ELRS_HOPS)
        reply("ERR args\n");
    else if (!elrs_uid_load(uid))
        reply("ERR uid\n");
    else if (fixed)
        tx_fixed_run(uid, seconds, channel, flip);
    else
        tx_run(uid, seconds, flip);
    memset(uid, 0, sizeof(uid));
    return true;
}
