"""
Minimal aiming visuals: screen-space crosshair, gradient aim line, optional shotgun spread cone.
Keeps alpha low so the playfield stays readable.
"""

from __future__ import annotations

import math
from typing import Tuple

import pygame


def draw_crosshair(screen: pygame.Surface, mx: int, my: int) -> None:
    """Small cross + dot at screen coordinates (always on top layer of HUD pass)."""
    arm = 5
    col = (235, 240, 250)
    shadow = (15, 18, 24)
    for ox, oy in ((1, 1), (-1, 1), (1, -1)):
        pygame.draw.line(screen, shadow, (mx - arm + ox, my + oy), (mx + arm + ox, my + oy), 1)
        pygame.draw.line(screen, shadow, (mx + ox, my - arm + oy), (mx + ox, my + arm + oy), 1)
    pygame.draw.line(screen, col, (mx - arm, my), (mx + arm, my), 1)
    pygame.draw.line(screen, col, (mx, my - arm), (mx, my + arm), 1)
    pygame.draw.circle(screen, col, (mx, my), 1)


def draw_aim_line(
    screen: pygame.Surface,
    camera,
    player_xy: Tuple[float, float],
    mouse_world_xy: Tuple[float, float],
) -> None:
    """
    Thin line from player toward cursor; stronger near the gun, fades toward the mouse.
    """
    px, py = player_xy
    mx, my = mouse_world_xy
    dx, dy = mx - px, my - py
    length = math.hypot(dx, dy)
    if length < 8:
        return
    segments = min(36, max(12, int(length / 24)))
    overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
    for i in range(segments):
        t0 = i / segments
        t1 = (i + 1) / segments
        # Fade toward cursor (end of line)
        a0 = int(72 * (1.0 - t0) ** 1.4)
        a1 = int(72 * (1.0 - t1) ** 1.4)
        if a0 < 4 and a1 < 4:
            continue
        wx0 = px + dx * t0
        wy0 = py + dy * t0
        wx1 = px + dx * t1
        wy1 = py + dy * t1
        sx0, sy0 = camera.world_to_screen(wx0, wy0)
        sx1, sy1 = camera.world_to_screen(wx1, wy1)
        col = (160, 200, 235, (a0 + a1) // 2)
        pygame.draw.line(overlay, col, (sx0, sy0), (sx1, sy1), 1)
    screen.blit(overlay, (0, 0))


def draw_shotgun_spread_cone(
    screen: pygame.Surface,
    camera,
    origin_xy: Tuple[float, float],
    aim_angle: float,
    half_spread_rad: float,
    length: float = 220.0,
) -> None:
    """
    Semi-transparent cone matching shotgun pellet spread (symmetric about aim direction).
    """
    ox, oy = origin_xy
    overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
    steps = 20
    pts = [camera.world_to_screen(ox, oy)]
    for i in range(steps + 1):
        t = -1.0 + 2.0 * (i / steps)
        ang = aim_angle + t * half_spread_rad
        wx = ox + math.cos(ang) * length
        wy = oy + math.sin(ang) * length
        pts.append(camera.world_to_screen(wx, wy))
    pygame.draw.polygon(overlay, (200, 160, 120, 18), pts)
    screen.blit(overlay, (0, 0))
