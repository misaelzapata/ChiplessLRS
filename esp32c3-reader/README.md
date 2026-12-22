# ESP32-C3 reader and simulator

Reads the sticks and switches of an ExpressLRS radio live with an ESP32-C3 on USB and shows them on a computer.
The board records raw samples from its Wi-Fi receiver; the computer decodes the LoRa packets and
tells the board which channel to listen to next.

| Command | What it does |
| --- | --- |
| `python -m elrs_bench.app` | Opens a window with live joysticks and a simulated drone |
| `python -m elrs_bench.app --source mouse` | The same, driven by the mouse. No hardware is needed |
| `python -m elrs_bench.reader` | Prints the stick and switch positions in the terminal |
| `python -m unittest` | Runs every test |

This is not a receiver to fly with: it needs a computer and catches 20 to 30 of the 250 packets
sent each second. It only listens, so it does not affect the radio or a drone bound to it.

## Tested with

- BETAFPV LiteRadio 3 (ELRS 2.4 GHz version) with its internal RF on, 250 Hz, running on battery
- An ESP32-C3 with 4 MB of flash and native USB
- macOS, Python 3.15

In bench runs it received 83% to 95% of the packets it asked for. No binding phrase is needed: it
works out the radio's hop sequence from the packets themselves, usually within 20 seconds.

SA is read from every packet. SB, SC and SD appear once the reader has heard one of the radio's sync
packets, which can take some seconds. In the simulator, SA starts the motors with the throttle down;
the other switches are only shown.

If all four sticks read 1499, the LiteRadio 3 is not sending its sticks yet. Turn it off and on
with the throttle down.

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

3. Close any other program that uses the board, turn the radio on and run the app.

## Build the firmware

The image is ESP-SDR at the commit in `firmware/upstream-commit.txt` with two added serial commands.
To rebuild it, check out that commit, apply `firmware/receiver.patch`, copy the two headers from
`firmware/` into `main/targets/esp32c3/` and build it for `esp32c3` with ESP-IDF.

## Folders

| Folder | Contents |
| --- | --- |
| `elrs_bench/` | Reader: board access, packet decoding and channel hopping |
| `elrs_bench/app/` | Window, stick sources and drone model |
| `firmware/` | Changes to ESP-SDR and the built image |
| `native/` | LoRa decoder in C, from the ESP32-S3 receiver with a shorter preamble requirement |
| `tests/` | Tests that run without hardware |

## License

GPL-3.0, like the rest of this repository.
