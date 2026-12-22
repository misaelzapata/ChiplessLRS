"""Where the stick positions come from: the radio through the ESP32-C3, or the mouse."""
import threading
import time

from .. import capture, lora
from ..follower import Follower
from .simulator import CENTER_US, HALF_RANGE_US, Sticks

STALE_AFTER_S = 0.5
RETRY_S = 2
RATE_WINDOW_S = 1.0
SWITCH_STEPS_US = (1000, 1500, 2000)
PLACEHOLDER_US = 1499  # sent on every stick by a LiteRadio 3 that has not started reading its sticks


class MouseSource:
    """Two on-screen sticks. The throttle stays where it is left; the others return to center."""

    def __init__(self):
        self.position = Sticks(switches=[SWITCH_STEPS_US[0]] * 4)

    def sticks(self):
        return self.position

    def status(self):
        return "mouse_ready", {}

    def move(self, axis, fraction):
        setattr(self.position, axis, CENTER_US + max(-1.0, min(1.0, fraction)) * HALF_RANGE_US)

    def release(self, axis):
        if axis != "throttle":
            setattr(self.position, axis, CENTER_US)

    def press(self, switch):
        """Move a switch to its next position. SA only has two."""
        steps = SWITCH_STEPS_US[::2] if switch == 0 else SWITCH_STEPS_US
        current = steps.index(self.position.switches[switch])
        self.position.switches[switch] = steps[(current + 1) % len(steps)]

    def close(self):
        pass


class RadioSource:
    """Receives the radio in a background thread and keeps the latest position."""

    def __init__(self):
        self._lock = threading.Lock()
        self._latest, self._times = None, []
        self._state = "searching"
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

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
            follower = Follower(recorder, on_status=lambda _: None)
            for reading in follower.readings(float("inf"), self._stop.is_set):
                roll, pitch, throttle, yaw = reading.sticks
                self.accept(Sticks(roll, pitch, throttle, yaw, list(reading.switches)), time.monotonic())
        finally:
            recorder.close()

    def accept(self, sticks, now):
        with self._lock:
            self._latest = sticks
            self._times = [t for t in self._times if now - t < RATE_WINDOW_S] + [now]

    def sticks(self, now=None):
        """Return the latest position, or None without a recent one."""
        now = time.monotonic() if now is None else now
        with self._lock:
            return self._latest if self._times and now - self._times[-1] < STALE_AFTER_S else None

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
