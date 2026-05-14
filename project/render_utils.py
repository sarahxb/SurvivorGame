"""Shared visual helpers (shadows, AO) — no gameplay."""

from __future__ import annotations

import math
from typing import Tuple

import pygame


def blit_entity_shadow(
    surface: pygame.Surface,
    camera,
    world_cx: float,
    world_cy: float,
    width: int = 40,
    height: int = 14,
    alpha: int = 72,
) -> None:
    sx, sy = camera.world_to_screen(world_cx, world_cy)
    sh = pygame.Surface((width, height), pygame.SRCALPHA)
    pygame.draw.ellipse(sh, (0, 0, 0, alpha), sh.get_rect())
    surface.blit(sh, (sx - width // 2, sy + 8))


def blit_soft_ao_tile(
    surface: pygame.Surface,
    camera,
    wx: float,
    wy: float,
    tile_size: int,
    strength: int = 18,
) -> None:
    """Subtle corner darkening at tile base (world aligned)."""
    sx, sy = camera.world_to_screen(wx, wy)
    s = pygame.Surface((tile_size, tile_size), pygame.SRCALPHA)
    pygame.draw.line(s, (0, 0, 0, strength), (0, tile_size - 1), (tile_size, tile_size - 1), 2)
    pygame.draw.line(s, (0, 0, 0, strength // 2), (0, 0), (0, tile_size), 2)
    surface.blit(s, (sx, sy))
