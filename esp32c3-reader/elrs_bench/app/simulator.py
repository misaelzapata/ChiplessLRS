"""A small self-levelling drone model that turns stick positions into movement."""
import math

from .sticks import HALF_RANGE_US, LOW_US, Sticks, deflection

THROTTLE_DOWN_US = 1050  # a stick at rest does not always reach the very bottom
MAX_TILT = math.radians(45)
MAX_YAW_RATE = math.radians(200)
TILT_RESPONSE_S = 0.12
YAW_RESPONSE_S = 0.08
GRAVITY = 9.81
HOVER_THROTTLE = 0.45
DRAG = 0.6
ROOM_M = 15.0
CEILING_M = 10.0
MAX_STEP_S = 0.05


def throttle_fraction(value):
    return max(0.0, min(1.0, (value - LOW_US) / (2 * HALF_RANGE_US)))


class Drone:
    """x is to the right, y is forward and z is up, in metres. Angles are in radians."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.x = self.y = self.z = 0.0
        self.vx = self.vy = self.vz = 0.0
        self.roll = self.pitch = self.heading = self.yaw_rate = 0.0
        self.running = False

    def update(self, sticks, seconds):
        """Advance the model. SA starts the motors; without a signal they stop."""
        sticks = sticks or Sticks()
        throttle = throttle_fraction(sticks.throttle)
        # Like a real flight controller, only start with the throttle at the bottom.
        self.running = sticks.armed and (self.running or sticks.throttle < THROTTLE_DOWN_US)
        while seconds > 0:
            step = min(seconds, MAX_STEP_S)
            self._step(sticks, throttle if self.running else 0.0, step)
            seconds -= step

    def _step(self, sticks, throttle, dt):
        on_ground = self.z <= 0 and throttle < HOVER_THROTTLE
        roll, pitch, yaw = (0.0, 0.0, 0.0) if on_ground or not self.running else (
            deflection(sticks.roll) * MAX_TILT, deflection(sticks.pitch) * MAX_TILT,
            deflection(sticks.yaw) * MAX_YAW_RATE)
        blend = 1 - math.exp(-dt / TILT_RESPONSE_S)
        self.roll += (roll - self.roll) * blend
        self.pitch += (pitch - self.pitch) * blend
        self.yaw_rate += (yaw - self.yaw_rate) * (1 - math.exp(-dt / YAW_RESPONSE_S))
        self.heading = (self.heading + self.yaw_rate * dt) % (2 * math.pi)

        thrust = GRAVITY * throttle / HOVER_THROTTLE
        right = thrust * math.sin(self.roll)
        forward = thrust * math.sin(self.pitch) * math.cos(self.roll)
        up = thrust * math.cos(self.pitch) * math.cos(self.roll)
        c, s = math.cos(self.heading), math.sin(self.heading)
        self.vx += (right * c + forward * s - DRAG * self.vx) * dt
        self.vy += (forward * c - right * s - DRAG * self.vy) * dt
        self.vz += (up - GRAVITY - DRAG * self.vz) * dt
        self.x = max(-ROOM_M, min(ROOM_M, self.x + self.vx * dt))
        self.y = max(-ROOM_M, min(ROOM_M, self.y + self.vy * dt))
        self.z = min(CEILING_M, self.z + self.vz * dt)
        if self.z <= 0:
            self.z = 0.0
            self.vx = self.vy = self.vz = 0.0
