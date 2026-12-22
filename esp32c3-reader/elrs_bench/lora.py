"""Find 250 Hz ELRS (SF6) packets in raw recordings, using the C decoder in native/."""
import ctypes
import subprocess
from pathlib import Path
from typing import NamedTuple

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
LIBRARY = ROOT / "build" / "liblora.dylib"
SAMPLE_RATE = 16e6
DECIMATION = 8
SPREADING_FACTOR = 6
FFT_SIZE = 32768
FILTER_TAPS = 97
MAX_PACKETS = 4
CHANNELS = 80
FIRST_CHANNEL_MHZ = 2400.4
_library = None


class Packet(NamedTuple):
    start_us: float  # when its preamble began, on the board's clock
    channel: int
    data: bytes
    inverted: bool


class _Packet(ctypes.Structure):
    _fields_ = [("start", ctypes.c_int32), ("data", ctypes.c_uint8 * 8), ("symbols", ctypes.c_uint8),
                ("fixed", ctypes.c_uint8), ("failed", ctypes.c_uint8), ("cfo", ctypes.c_int16),
                ("level", ctypes.c_uint16)]


def build():
    """Compile the decoder when it is missing or older than its source."""
    source = ROOT / "native" / "lora_rx.c"
    if LIBRARY.exists() and LIBRARY.stat().st_mtime > source.stat().st_mtime:
        return
    LIBRARY.parent.mkdir(exist_ok=True)
    subprocess.run(["cc", "-O2", "-shared", "-fPIC", str(source), "-lm", "-o", str(LIBRARY)], check=True)


def _load():
    global _library
    if _library is None:
        _library = ctypes.CDLL(str(LIBRARY))
        _library.lora_rx_scratch.restype = ctypes.c_uint32
        _library.lora_rx_decode.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint,
                                            ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p]
    return _library


def _channel_filter():
    n = np.arange(FILTER_TAPS) - FILTER_TAPS // 2
    taps = np.sinc(n * 2 * 0.62e6 / SAMPLE_RATE) * np.hamming(FILTER_TAPS)
    return np.fft.fft(taps / taps.sum(), FFT_SIZE)


def _decode_channel(library, narrow, inverted):
    iq = np.empty(2 * len(narrow), np.int8)
    iq[::2] = np.clip(narrow.real, -127, 127)
    iq[1::2] = np.clip(narrow.imag * (1 if inverted else -1), -127, 127)
    scratch = ctypes.create_string_buffer(library.lora_rx_scratch(SPREADING_FACTOR) + 16)
    aligned = (ctypes.addressof(scratch) + 15) & ~15
    found = (_Packet * MAX_PACKETS)()
    count = library.lora_rx_decode(iq.ctypes.data, len(narrow), SPREADING_FACTOR, found, MAX_PACKETS, aligned)
    return [(bytes(p.data), p.start) for p in found[:count] if not p.failed]


def _normalize(narrow):
    return narrow * 30 / (np.sqrt(np.percentile(abs(narrow) ** 2, 80)) + 1e-9)


def to_complex(raw):
    """Return a recording as complex samples."""
    # The board delivers Q negated, which mirrors the spectrum around the tuned frequency.
    return raw[::2].astype(np.float32) - 1j * raw[1::2]


def _packets(narrow, channel, start_us, inverted=(False, True)):
    # The binding phrase decides whether the radio inverts IQ, so both forms are tried until it is known.
    library = _load()
    narrow = _normalize(narrow)
    return [Packet(start_us + offset / 2, channel, data, form)
            for form in inverted for data, offset in _decode_channel(library, narrow, form)]


def decode_channel(start_us, channel, raw, inverted=(False, True)):
    """Decode a one-channel recording at 2 MS/s."""
    return _packets(to_complex(raw), channel, start_us, inverted)


def decode_wide(start_us, tuned_mhz, raw):
    """Decode every channel inside a 16 MS/s recording."""
    signal = to_complex(raw)
    signal -= signal.mean()
    time_axis = np.arange(len(signal)) / SAMPLE_RATE
    response, delay = _channel_filter(), FILTER_TAPS // 2
    packets = []
    for channel in range(CHANNELS):
        offset = FIRST_CHANNEL_MHZ + channel - tuned_mhz
        if abs(offset) > 7.6:
            continue
        shifted = np.fft.fft(signal * np.exp(-2j * np.pi * offset * 1e6 * time_axis), FFT_SIZE)
        narrow = np.fft.ifft(shifted * response)[delay:delay + len(signal)][::DECIMATION]
        packets += _packets(narrow, channel, start_us)
    return packets
