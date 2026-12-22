# ESP32-C3 radio reader

Reads the sticks and switches of an ExpressLRS radio live with an ESP32-C3, which has no LoRa hardware:
it records raw samples with its Wi-Fi receiver. There are two ways to decode them:

- **On the ESP32-C3.** It receives the radio by itself, without a computer, and drives servos.
- **On a computer.** It shows the raw signal too, and needs no pairing.

Both show the sticks, the switches, the packets and a simulated drone in the same window.

[![The reader receiving a LiteRadio 3](docs/demo.webp)](docs/demo.mp4)

Everything shown was received over the air from a BETAFPV LiteRadio 3. [Full video, 48 seconds](docs/demo.mp4).

## What the window shows

| Part | Contents |
| --- | --- |
| Left | Both sticks, the four channel values in microseconds, the switches SA to SD and a chart of the last 10 seconds |
| Simulated drone | Turn SA on with the throttle down to start it, then fly it with the sticks |
| Recorded signal | Spectrogram of the last recording: LoRa preamble, sync word and first data symbols |
| Decoded packet | The 48 data bits of that packet, colored by field |
| Latest packets | Time on the board's clock, place in the hop, raw bytes and the switch each packet carries |

### Flying the simulated drone

![The sticks fly the simulated drone](docs/flight.webp)

### Switches

![SA, SB, SC and SD changing](docs/switches.webp)

### Raw packets

![Bits and bytes of each packet](docs/packets.webp)

Each color is one field of the packet, most significant bit first. The bytes are shown as received.
The wider pattern in some of the recorded signals does not stop the packets from being decoded.

The checksum and the channels are hidden because they identify the link between a radio and its
receiver. `--show-link-id` shows them; do not publish a recording made with it.

## What a packet contains

At 250 Hz, ExpressLRS sends 8 bytes in Wide switch mode:

| Bits | Contents |
| --- | --- |
| 2 | Packet type: sticks, sync, or data |
| 6 + 8 | 14-bit checksum, mixed with the link's ID and the packet's place in the hop |
| 4 × 10 | Roll, pitch, throttle and yaw |
| 7 | One of the other switches, in turns |
| 1 | SA (AUX1), in every packet |

## How it works

1. **Record.** The board tunes its Wi-Fi receiver at an exact time and records 2 ms: either 16 MHz of
   the band, or one channel at 2 MS/s.
2. **Decode.** A C decoder finds LoRa packets (SF6, 812.5 kHz) in the recording.
3. **Learn the link.** The first packets give the checksum key. The key leaves 131,072 possible hop
   sequences, and the channels seen so far single out the right one. No binding phrase is needed.
4. **Follow.** The computer asks for one channel at a time, just before the radio transmits on it, and
   corrects the drift between the two clocks with every packet.
5. **Tell the switches apart.** Each switch appears twice in a 16-packet cycle, so the values
   themselves show which one is which. Sync packets confirm it when they are heard.

That is how the computer does it. On its own, the ESP32-C3 already knows the link from pairing. It waits
on the channel that the radio returns to every 1.28 seconds, tries the places in the hop sequence that
use it, and then records, decodes and hops about 80 times per second.

## Receive without a computer

Pair once, with the radio on. Press the board's BOOT button, or press P in the window. The board learns
the link by listening to the radio, with no binding phrase, and stores it:

From then on the board looks for that radio whenever it has power. While a program uses its USB port, it
waits until the port has been quiet for ten seconds.

| Pin | Output | Control on a LiteRadio 3 |
| --- | --- | --- |
| GPIO 2 | Servo, channel 1 | Roll |
| GPIO 3 | Servo, channel 2 | Pitch |
| GPIO 4 | Servo, channel 3 | Throttle |
| GPIO 5 | Servo, channel 4 | Yaw |
| GPIO 6 | Servo, channel 5 | SA |
| GPIO 7 | Servo, channel 6 | SB |
| GPIO 10 | CRSF, 420000 baud | All, for a flight controller |

One second after the last packet, the throttle output goes to its minimum and the other servos to the
center, and CRSF stops.

Power servos from their own 5 V supply and connect its ground to the board's. Two small servos on the
board's supply make its voltage drop until it restarts; the window says so when that happens.

## Results

Measured on a bench with a LiteRadio 3 at 250 Hz:

| Measurement | On the ESP32-C3 | On a computer |
| --- | --- | --- |
| Readings per second | 78 to 82 | 15 to 30 |
| Requested packets received | 99% | 83% to 96% |
| Time to find the radio | Usually 1 to 5 seconds | Usually 10 to 20 seconds |

Servo outputs were tried with one servo. CRSF has only been checked in software, and nothing here has
been flown. The board reads about one packet in three and sends no telemetry. It only listens, so it does
not affect the radio or a drone bound to it. The drone on screen is a simple model, not a flight
simulator; SB, SC and SD are shown but do not change it.

## Tested with

- BETAFPV LiteRadio 3, ELRS 2.4 GHz version, with its internal RF on, running on battery
- An ESP32-C3 with 4 MB of flash and native USB
- macOS, Python 3.15

If all four sticks read 1499, the LiteRadio 3 is not sending its sticks yet. Turn it off and on with
the throttle down.

## Set up

1. Install the tools. A C compiler is also needed.

   ```
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt esptool
   ```

2. Install [ESP-SDR](https://espargos.net/espsdr/) for the ESP32-C3 on the board, then replace its
   application with the one in this folder (use your own port):

   ```
   .venv/bin/esptool --chip esp32c3 --port /dev/cu.usbmodem11101 write-flash 0x10000 firmware/esp32c3-app.bin
   ```

3. Close any other program that uses the board and turn the radio on.

| Command | What it does |
| --- | --- |
| `.venv/bin/python -m elrs_bench.app` | Opens the window, decoding on the computer |
| `.venv/bin/python -m elrs_bench.app --standalone` | Opens the window with what the board decodes by itself; press P to pair |
| `.venv/bin/python -m elrs_bench.reader` | Prints the sticks and switches in the terminal |
| `.venv/bin/python -m unittest` | Runs every test; no hardware is needed |

## Build the firmware

The image is ESP-SDR at the commit in `firmware/upstream-commit.txt` with the receiver added. To rebuild
it, check out that commit with its submodules, apply `firmware/esp-sdr.patch`, copy the files in
`firmware/src/` into `main/targets/esp32c3/` and build it for `esp32c3` with ESP-IDF.

The tests compile the receiver's code for the computer and run it against a simulated radio
(`tests/firmware/`), including lost packets, a pause in the signal and packets that come late.

## Folders

| Folder | Contents |
| --- | --- |
| `docs/` | Demo video and clips |
| `elrs_bench/` | Board access, packet decoding, channel hopping and switches |
| `elrs_bench/app/` | The window and the simulated drone |
| `firmware/` | Built image and changes to ESP-SDR |
| `firmware/src/` | The standalone receiver: channel filter, LoRa decoder, hopping, pairing, servos and CRSF |
| `native/` | LoRa decoder in C, from the ESP32-S3 receiver with a shorter preamble requirement |
| `tests/` | Tests |

## License

GPL-3.0, like the rest of this repository.
