"""Draws the simulated drone in perspective, from a camera that follows it."""
import math

import pygame

SKY, FLOOR_LINE, SHADOW = (24, 30, 38), (58, 70, 84), (12, 15, 19)
FRAME, FRONT, REAR = (200, 208, 216), (255, 138, 122), (77, 163, 255)
CAMERA_BACK_M, CAMERA_UP_M = 3.2, 1.5
CAMERA_TILT = math.radians(17)
NEAR_M = 0.15
GRID_REACH_M = 14
ARM_M, ROTOR_M = 0.42, 0.24
ROTOR_POINTS = 18


def body_to_world(point, drone):
    """Rotate a body point by roll, pitch and heading, then move it to the drone's position."""
    x, y, z = point
    x, z = x * math.cos(drone.roll) + z * math.sin(drone.roll), z * math.cos(drone.roll) - x * math.sin(drone.roll)
    y, z = y * math.cos(drone.pitch) + z * math.sin(drone.pitch), z * math.cos(drone.pitch) - y * math.sin(drone.pitch)
    c, s = math.cos(drone.heading), math.sin(drone.heading)
    return drone.x + x * c + y * s, drone.y + y * c - x * s, drone.z + z


class Camera:
    """Stays behind the drone at a fixed bearing, so that turns are visible."""

    def __init__(self, area, drone):
        self.area, self.drone = area, drone
        self.scale = area.height * 0.95

    def to_view(self, point):
        x = point[0] - self.drone.x
        y = point[1] - self.drone.y + CAMERA_BACK_M
        z = point[2] - self.drone.z * 0.85 - CAMERA_UP_M
        c, s = math.cos(CAMERA_TILT), math.sin(CAMERA_TILT)
        return x, y * c - z * s, y * s + z * c

    def to_screen(self, view):
        x, depth, height = view
        return self.area.centerx + self.scale * x / depth, self.area.centery - self.scale * height / depth

    def segment(self, a, b):
        """Project a line, cut at the near plane. Return None when it is behind the camera."""
        a, b = self.to_view(a), self.to_view(b)
        if a[1] < NEAR_M and b[1] < NEAR_M:
            return None
        if a[1] < NEAR_M or b[1] < NEAR_M:
            t = (NEAR_M - a[1]) / (b[1] - a[1])
            cut = tuple(p + (q - p) * t for p, q in zip(a, b))
            a, b = (cut, b) if a[1] < NEAR_M else (a, cut)
        return self.to_screen(a), self.to_screen(b)


def draw(surface, area, drone):
    surface.set_clip(area)
    pygame.draw.rect(surface, SKY, area)
    camera = Camera(area, drone)
    _draw_floor(surface, camera, drone)
    _draw_drone(surface, camera, drone)
    surface.set_clip(None)


def _draw_floor(surface, camera, drone):
    cx, cy = round(drone.x), round(drone.y)
    for i in range(-GRID_REACH_M, GRID_REACH_M + 1):
        for a, b in (((cx + i, cy - GRID_REACH_M, 0), (cx + i, cy + GRID_REACH_M, 0)),
                     ((cx - GRID_REACH_M, cy + i, 0), (cx + GRID_REACH_M, cy + i, 0))):
            if line := camera.segment(a, b):
                pygame.draw.aaline(surface, FLOOR_LINE, *line)


def _ring(center, transform):
    angles = (2 * math.pi * i / ROTOR_POINTS for i in range(ROTOR_POINTS))
    return [transform((center[0] + ROTOR_M * math.cos(a), center[1] + ROTOR_M * math.sin(a), center[2])) for a in angles]


def _draw_drone(surface, camera, drone):
    rotors = [(sx * ARM_M, sy * ARM_M, 0.05) for sx in (-1, 1) for sy in (-1, 1)]
    project = lambda point: camera.to_screen(camera.to_view(point))
    on_floor = lambda point: (*body_to_world(point, drone)[:2], 0.0)
    in_air = lambda point: body_to_world(point, drone)
    if camera.to_view((drone.x, drone.y, 0))[1] > 1:
        for rotor in rotors:
            pygame.draw.polygon(surface, SHADOW, [project(p) for p in _ring(rotor, on_floor)])
    for rotor in rotors:
        pygame.draw.line(surface, FRAME, project(in_air((0, 0, 0))), project(in_air(rotor)), 5)
    for rotor in rotors:
        color = FRONT if rotor[1] > 0 else REAR
        pygame.draw.polygon(surface, color, [project(p) for p in _ring(rotor, in_air)], 3)
    pygame.draw.line(surface, FRONT, project(in_air((0, 0, 0.02))), project(in_air((0, 0.4, 0.02))), 7)
