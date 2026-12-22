"""Receives the radio in the background for the window."""
import threading
import time
from collections import deque

from .. import capture, lora
from ..follower import Follower
from ..standalone import StandaloneReceiver
from .sticks import Sticks

STALE_AFTER_S = 0.5
RETRY_S = 2
SHOW_LOW_VOLTAGE_S = 10
RATE_WINDOW_S = 1.0
HISTORY = 12
TRAIL_S = 10
PLACEHOLDER_US = 1499  # sent on every stick by a LiteRadio 3 that has not started reading its sticks


class RadioSource:
    def __init__(self):
        self._lock = threading.Lock()
        self._times, self._history, self._trail = [], deque(maxlen=HISTORY), []
        self._state = "searching"
        self._follower = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._thread.start()
        return self

    def _run(self):
        lora.build()
        while not self._stop.is_set():
            port = capture.find_port()
            if not port:
                self._state = "no_board"
            else:
                try:
                    self._receive(port)
                except OSError:  # unplugged, or in use by another program
                    self._state = "board_busy"
            self._stop.wait(RETRY_S)

    def _receive(self, port):
        recorder = capture.Recorder(port)
        self._state = "searching"
        try:
            self._follower = Follower(recorder, on_status=lambda _: None)
            for reading in self._follower.readings(float("inf"), self._stop.is_set):
                self.accept(reading, time.monotonic())
        finally:
            recorder.close()

    def accept(self, reading, now):
        with self._lock:
            self._history.append(reading)
            self._trail = [(t, sticks) for t, sticks in self._trail if now - t < TRAIL_S] + [(now, reading.sticks)]
            self._times = [t for t in self._times if now - t < RATE_WINDOW_S] + [now]

    def history(self):
        """Return the latest readings, oldest first."""
        with self._lock:
            return list(self._history)

    def trail(self):
        """Return (time, sticks) for the last seconds, oldest first."""
        with self._lock:
            return self._trail

    def counts(self):
        """Return how many packets have been asked for and received."""
        return (self._follower.requested, self._follower.received) if self._follower else (0, 0)

    def sticks(self, now=None):
        """Return the latest position, or None without a recent one."""
        now = time.monotonic() if now is None else now
        with self._lock:
            if not self._times or now - self._times[-1] > STALE_AFTER_S:
                return None
            reading = self._history[-1]
        return Sticks(*reading.sticks, list(reading.switches))

    def status(self, now=None):
        """Return a message name and its values."""
        now = time.monotonic() if now is None else now
        sticks = self.sticks(now)
        if sticks is None:
            return self._state, {}
        if {sticks.roll, sticks.pitch, sticks.throttle, sticks.yaw} == {PLACEHOLDER_US}:
            return "placeholder", {}
        with self._lock:
            return "following", {"rate": sum(now - t < RATE_WINDOW_S for t in self._times)}

    def close(self):
        self._stop.set()
        self._thread.join(timeout=5)


class StandaloneSource(RadioSource):
    """The same for a board that decodes by itself and only reports the result."""

    def __init__(self):
        super().__init__()
        self._receiver = None
        self._pair_wanted = False

    def pair(self):
        """Learn the link of the radio that is on."""
        self._pair_wanted = True
        if self._receiver:
            self._receiver.pair()

    def _receive(self, port):
        receiver = self._receiver = StandaloneReceiver(port)
        if self._pair_wanted:
            receiver.pair()
        self._pair_wanted = False
        self._state = "searching"
        try:
            for reading in receiver.readings(self._stop.is_set):
                self.accept(reading, time.monotonic())
        except LookupError:
            self._state = "not_paired"
        finally:
            receiver.close()

    def status(self, now=None):
        now = time.monotonic() if now is None else now
        if not self._receiver:
            return super().status(now)
        low = self._receiver.low_voltage_at
        if low is not None and now - low < SHOW_LOW_VOLTAGE_S:
            return "low_voltage", {}
        return ("pairing", {}) if self._receiver.pairing else super().status(now)
