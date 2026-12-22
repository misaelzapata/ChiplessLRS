<div align="center">
  <img src="assets/logo.webp" alt="Hoarder Aerospace ChiplessLRS animated logo" width="640" />

  <p><strong>An ExpressLRS receiver with no radio chip</strong></p>
  <p>A Seeed Studio XIAO ESP32-S3 receives ExpressLRS 2.4 GHz packets with its own Wi-Fi radio and drives six servo outputs.</p>

  <p>
    <a href="https://www.youtube.com/@hoardersam10"><img src="https://img.shields.io/badge/YouTube-Channel-FF0000?logo=youtube&amp;logoColor=white" alt="YouTube channel" /></a>
    <img src="https://img.shields.io/badge/chip-ESP32--S3-111111" alt="ESP32-S3" />
    <img src="https://img.shields.io/badge/input-ELRS%203.x-6f42c1" alt="ELRS 3.x" />
    <img src="https://img.shields.io/badge/output-PWM-orange" alt="PWM" />
  </p>

  <p>
    <img src="assets/banner.jpg" alt="A standard ExpressLRS receiver with two chips next to ChiplessLRS on a XIAO ESP32-S3 with one chip" width="100%" />
  </p>

  <p><strong>The only hardware you need:</strong> <a href="https://link.amazon/B0fY0fiEX">Seeed Studio XIAO ESP32-S3 on Amazon</a></p>
</div>

---

## What it is

ExpressLRS receivers normally pair a microcontroller with a dedicated LoRa radio chip.
ChiplessLRS has none: the ESP32-S3 captures raw samples from its own 2.4 GHz Wi-Fi receiver,
demodulates the LoRa packets in software and follows the transmitter's frequency hopping.

- Binds to an ExpressLRS 3.x transmitter with your binding phrase
- Starts receiving by itself at power-up, no PC needed
- Channels 1 to 6 as 50 Hz servo PWM on pins D0 to D5
- The orange LED is on while packets arrive
- Failsafe and a watchdog built in

**Transmitter settings:** ExpressLRS 3.x, 2.4 GHz, 250 Hz packet rate, telemetry ratio 1:2,
Wide switch mode.

## Reading a radio with an ESP32-C3

[![ESP32-C3 reader receiving a LiteRadio 3](esp32c3-reader/docs/demo.webp)](esp32c3-reader/)

[esp32c3-reader/](esp32c3-reader/) shows a radio's sticks, switches and raw packets live on a computer.
It was added in this fork and is separate from the ESP32-S3 receiver described here.

## Wiring

| Channel | XIAO pin | On signal loss |
| --- | --- | --- |
| 1 | D0 | 1500 µs |
| 2 | D1 | 1500 µs |
| 3 (throttle) | D2 | 988 µs |
| 4 | D3 | 1500 µs |
| 5 | D4 | 1500 µs |
| 6 | D5 | 1500 µs |

Power the servos from their own 5 V supply and connect its ground to the XIAO's GND.

## Flash your own ESP32-S3

1. Install esptool: `pip install esptool`
2. Plug in the XIAO over USB-C and flash the full image (replace COM4 with your port):

   ```
   python -m esptool --chip esp32s3 --port COM4 write-flash 0x0 release/ChiplessLRS-full.bin
   ```

3. Open a serial terminal on the same port, with newline line endings, and enter your binding phrase:

   ```
   ELRSPHRASE your binding phrase
   ```

   The board answers `OK`. Switch on your transmitter: the LED should light up within about 20 seconds.

To update later without losing your binding, flash only the app:
`write-flash 0x10000 release/ChiplessLRS-app.bin`.

| Serial command | What it does |
| --- | --- |
| `ELRSPHRASE <phrase>` | Store the binding phrase |
| `ELRSUID?` | Is a binding stored? |
| `ELRSUID CLEAR` | Forget the binding |

## Build it yourself

Install [ESP-IDF 6.2](https://docs.espressif.com/projects/esp-idf/en/latest/esp32s3/get-started/),
then in `esp-sdr-main`:

```
idf.py -DIDF_TARGET=esp32s3 "-DSDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.defaults.iqb" build
```

Flash `build/esp_sdr.bin` to 0x10000 as above. The second defaults file turns on the PSRAM that
the receiver needs.

<details>
<summary>SHA-256 of the images</summary>

```
ee1547ec67fb52654dfa293538c6572a6b395d1d78405980713d8c1ee29c98d5  ChiplessLRS-full.bin
cf287cb85936b996e94e2df30f5042a0e76fd1404f9d8ab05ee547104ca0d7d7  ChiplessLRS-app.bin
```
</details>

## Repository

| Folder | Contents |
| --- | --- |
| [esp-sdr-main/](esp-sdr-main/) | Firmware source; the receiver is in `main/targets/esp32s3/` |
| [release/](release/) | Firmware images |
| [esp32c3-reader/](esp32c3-reader/) | Live radio reader with raw packets and a simulated drone, for a computer with an ESP32-C3. Tested with a LiteRadio 3 |

## Credits

Built on [ESP-SDR](https://espargos.net/espsdr/) by ESPARGOS, which turns the ESP32's Wi-Fi
receiver into a software-defined radio. The protocol follows the
[ExpressLRS](https://github.com/ExpressLRS/ExpressLRS) 3.5.5 source, and the LoRa coding tables
were checked against [gr-lora_sdr](https://github.com/tapparelj/gr-lora_sdr). ChiplessLRS is not
affiliated with the ExpressLRS project.

Developed with help from ChatGPT Codex and Claude.

As an Amazon Associate I earn from qualifying purchases.

## License

GPL-3.0, see [LICENSE](LICENSE). ESP-SDR is licensed under the GPL-3.0,
and ChiplessLRS is a modified version of it, changed in December 2026, under the same license.
