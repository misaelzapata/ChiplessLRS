/* The onboard blue LED: blinks fast while a pairing attempt is running, and briefly once every few
 * seconds otherwise, as a sign of life. Included by elrs_receiver.h. GPIO8, active-low: LOW turns it on. */
#include "driver/gpio.h"
#include "esp_timer.h"

#define PAIR_LED_PIN           GPIO_NUM_8
#define PAIR_LED_BLINK_US      250000  /* on, then off, this long while pairing */
#define PAIR_LED_HEARTBEAT_US  3000000 /* otherwise: one flash in this long */
#define PAIR_LED_FLASH_US      50000   /* how long that flash lasts */

static void pair_led_begin(void) {
    const gpio_config_t led = {.pin_bit_mask = 1ull << PAIR_LED_PIN, .mode = GPIO_MODE_OUTPUT};
    gpio_config(&led);
    gpio_set_level(PAIR_LED_PIN, 1); /* off */
}
static void pair_led_set(bool on) {
    gpio_set_level(PAIR_LED_PIN, !on);
}
/* Called often, in every state: decides the LED's level from the clock. */
static void pair_led_tick(bool pairing) {
    const int64_t t = esp_timer_get_time();
    pair_led_set(pairing ? (t / PAIR_LED_BLINK_US) % 2 == 0 : t % PAIR_LED_HEARTBEAT_US < PAIR_LED_FLASH_US);
}
