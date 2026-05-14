"""
Atmospheric lighting for pygame-ce: ambient darkness, additive flashlight cone,
muzzle flash dip, edge vignette. Uses BLEND_RGBA_ADD for soft lights.
"""

from __future__ import annotations

import math
from typing import Optional, Tuple

import pygame


class LightingSystem:
    """Replaces legacy LightingOverlay with richer atmosphere (API-compatible methods)."""

    def __init__(self, screen_w: int, screen_h: int) -> None:
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.darkness_alpha = 88
        self.tint = (18, 22, 32)
        self._muzzle_timer = 0.0
        self._muzzle_peak = 0.0
        self._additive = pygame.Surface((screen_w, screen_h), pygame.SRCALPHA)
        self._vignette = self._make_vignette(screen_w, screen_h)

    @staticmethod
    def _make_vignette(w: int, h: int) -> pygame.Surface:
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        cx, cy = w // 2, h // 2
        max_r = int(math.hypot(cx, cy)) + 8
        for r in range(max_r, 0, -3):
            t = r / max_r
            a = int(28 * (t**1.8))
            pygame.draw.ellipse(surf, (0, 0, 0, a), pygame.Rect(cx - r, cy - r, r * 2, r * 2), width=0)
        return surf

    def trigger_muzzle_flash(self, strength: float = 1.0) -> None:
        self._muzzle_peak = max(self._muzzle_peak, strength)
        self._muzzle_timer = max(self._muzzle_timer, 0.09 * strength)

    def set_ambient(self, darkness_alpha: int, tint: Tuple[int, int, int]) -> None:
        # Cap darkness so the world never reads as a solid black screen on common displays.
        self.darkness_alpha = int(max(22, min(105, darkness_alpha)))
        self.tint = tint

    def update(self, dt: float) -> None:
        if self._muzzle_timer > 0:
            self._muzzle_timer -= dt
            if self._muzzle_timer <= 0:
                self._muzzle_peak = 0.0

    def _cone_additive(self, surf: pygame.Surface, px: int, py: int, angle: float) -> None:
        # Short, soft cone — fewer / smaller blits so additive blend does not read as a solid white beam.
        n = 7
        for i in range(n):
            t = i / max(1, n - 1)
            dist = 22.0 + t * 160.0
            cx = px + math.cos(angle) * dist
            cy = py + math.sin(angle) * dist
            rad = max(2, int(14 * (1.05 - t * 0.95)))
            a = int(5 + (1.0 - t) * 14)
            col = (28, 34, 48, min(28, a))
            pygame.draw.circle(surf, col, (int(cx), int(cy)), rad)

    def draw(
        self,
        screen: pygame.Surface,
        player_screen_pos: Tuple[int, int],
        aim_angle: float = 0.0,
        *,
        flashlight: bool = True,
        radial_surface: Optional[pygame.Surface] = None,
        safe_mode: bool = False,
    ) -> None:
        _ = radial_surface
        px, py = player_screen_pos

        # Safe interior (e.g. chamber): no atmospheric darkness or vignette.
        # Apply only a faint warm wash so the room reads as "indoor lit".
        if safe_mode:
            warm = pygame.Surface((self.screen_w, self.screen_h), pygame.SRCALPHA)
            warm.fill((255, 215, 160, 14))
            screen.blit(warm, (0, 0), special_flags=pygame.BLEND_RGBA_ADD)
            return

        alpha = self.darkness_alpha
        if self._muzzle_timer > 0 and self._muzzle_peak > 0:
            t = min(1.0, self._muzzle_timer / 0.1)
            alpha = max(48, alpha - int(55 * self._muzzle_peak * t))

        overlay = pygame.Surface((self.screen_w, self.screen_h), pygame.SRCALPHA)
        overlay.fill((*self.tint, alpha))
        screen.blit(overlay, (0, 0))

        if flashlight:
            self._additive.fill((0, 0, 0, 0))
            pygame.draw.circle(self._additive, (48, 54, 68, 22), (px, py), 34)
            self._cone_additive(self._additive, px, py, aim_angle)
            screen.blit(self._additive, (0, 0), special_flags=pygame.BLEND_RGBA_ADD)

        screen.blit(self._vignette, (0, 0))


# Backwards compatibility alias
LightingOverlay = LightingSystem
