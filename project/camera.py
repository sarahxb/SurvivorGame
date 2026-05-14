"""
Camera follows the player with smoothing, plus optional screen shake (shooting, kills).
"""

from __future__ import annotations

import math
import random
from typing import Tuple

import pygame


class Camera:
    """World-to-screen: subtract camera position (with shake) from world coords."""

    def __init__(self, screen_width: int, screen_height: int, smoothing: float = 10.0) -> None:
        self.screen_width = screen_width
        self.screen_height = screen_height
        self.smoothing = smoothing
        self.zoom = 1.0
        self.x = 0.0
        self.y = 0.0
        self._shake_time = 0.0
        self._shake_duration = 0.0
        self._shake_mag = 0.0
        self._shake_offset = pygame.math.Vector2(0, 0)

    def set_zoom(self, z: float) -> None:
        """1.0 = default; <1 zooms out (see more world), >1 zooms in."""
        self.zoom = max(0.55, min(1.45, float(z)))

    def _half_view_world(self) -> Tuple[float, float]:
        z = self.zoom
        return self.screen_width / (2.0 * z), self.screen_height / (2.0 * z)

    def center_on(self, target_x: float, target_y: float) -> None:
        """Snap camera to center on target (no smoothing)."""
        hw, hh = self._half_view_world()
        self.x = target_x - hw
        self.y = target_y - hh

    def center_on_smooth(self, target_x: float, target_y: float, dt: float) -> None:
        """Smoothly interpolate camera toward keeping target centered."""
        hw, hh = self._half_view_world()
        tx = target_x - hw
        ty = target_y - hh
        k = 1.0 - math.exp(-self.smoothing * dt)
        self.x += (tx - self.x) * k
        self.y += (ty - self.y) * k

    def add_shake(self, magnitude: float, duration: float) -> None:
        if duration <= 0:
            return
        if magnitude >= self._shake_mag or self._shake_time <= 0:
            self._shake_mag = magnitude
            self._shake_duration = duration
            self._shake_time = duration

    def update(self, dt: float) -> None:
        if self._shake_time > 0:
            self._shake_time -= dt
            factor = max(0.0, self._shake_time / self._shake_duration) if self._shake_duration > 0 else 0.0
            mag = self._shake_mag * factor
            if self._shake_time <= 0:
                self._shake_mag = 0.0
                self._shake_duration = 0.0
                self._shake_offset.update(0, 0)
            else:
                self._shake_offset.x = random.uniform(-mag, mag)
                self._shake_offset.y = random.uniform(-mag, mag)
        else:
            self._shake_offset.update(0, 0)

    def world_to_screen(self, wx: float, wy: float) -> Tuple[int, int]:
        z = self.zoom
        sx = (wx - self.x) * z + self._shake_offset.x
        sy = (wy - self.y) * z + self._shake_offset.y
        return int(sx), int(sy)

    def screen_to_world(self, sx: float, sy: float) -> Tuple[float, float]:
        z = self.zoom
        wx = (sx - self._shake_offset.x) / z + self.x
        wy = (sy - self._shake_offset.y) / z + self.y
        return wx, wy

    @property
    def offset(self) -> pygame.math.Vector2:
        return pygame.math.Vector2(self.x - self._shake_offset.x, self.y - self._shake_offset.y)
