"""
Frame-based animation timing for pygame-ce (no gameplay logic).
"""

from __future__ import annotations

from typing import List, Optional

import pygame


class Animation:
    """Plays a list of surfaces in order at `fps` frames per second."""

    __slots__ = ("frames", "fps", "_t", "_idx", "loop")

    def __init__(self, frames: List[pygame.Surface], fps: float = 8.0, loop: bool = True) -> None:
        self.frames = frames
        self.fps = max(0.01, fps)
        self._t = 0.0
        self._idx = 0
        self.loop = loop

    def reset(self) -> None:
        self._t = 0.0
        self._idx = 0

    def update(self, dt: float) -> None:
        if not self.frames:
            return
        self._t += dt
        step = 1.0 / self.fps
        while self._t >= step:
            self._t -= step
            self._idx += 1
            if self._idx >= len(self.frames):
                if self.loop:
                    self._idx = 0
                else:
                    self._idx = len(self.frames) - 1
                    break

    def current(self) -> Optional[pygame.Surface]:
        if not self.frames:
            return None
        return self.frames[self._idx]

    @property
    def done(self) -> bool:
        return not self.loop and self._idx >= len(self.frames) - 1 and self._t >= 0
