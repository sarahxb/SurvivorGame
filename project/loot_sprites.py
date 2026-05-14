"""
Procedural pixel-art sprites for world loot pickups.
Each item gets a recognisable silhouette + shading + outline so the world
shows real items, not colored rectangles. Style: top-down, post-apocalyptic
(faded paint, dirt streaks, rust where appropriate).

Public API: build_loot_sprites(tile_size) -> Dict[item_id, pygame.Surface]
The keys correspond to ItemId values from inventory.py.
"""

from __future__ import annotations

import random
from typing import Dict, Tuple

import pygame


# -----------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------


def _outline_rect(surf: pygame.Surface, rect: pygame.Rect, color, width: int = 1, radius: int = 0) -> None:
    pygame.draw.rect(surf, color, rect, width, border_radius=radius)


def _dirt_streaks(surf: pygame.Surface, color, count: int = 6, seed: int = 0) -> None:
    rng = random.Random(seed if seed else id(surf))
    w, h = surf.get_size()
    for _ in range(count):
        x = rng.randint(2, max(2, w - 3))
        y = rng.randint(2, max(2, h - 3))
        length = rng.randint(1, max(2, w // 4))
        pygame.draw.line(surf, color, (x, y), (x + rng.choice([-1, 1]) * length, y + rng.randint(-1, 1)), 1)


def _shadow_oval(surf: pygame.Surface, cx: int, cy: int, rx: int, ry: int, alpha: int = 70) -> None:
    sh = pygame.Surface((rx * 2, ry * 2), pygame.SRCALPHA)
    pygame.draw.ellipse(sh, (0, 0, 0, alpha), pygame.Rect(0, 0, rx * 2, ry * 2))
    surf.blit(sh, (cx - rx, cy - ry))


# -----------------------------------------------------------------------------
# Consumables
# -----------------------------------------------------------------------------


def make_food_can(size: int = 28) -> pygame.Surface:
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    _shadow_oval(s, size // 2, size - 4, size // 2 - 2, 3, 80)
    body = pygame.Rect(3, 4, size - 6, size - 8)
    pygame.draw.rect(s, (170, 165, 150), body)
    pygame.draw.rect(s, (210, 205, 190), body.inflate(-2, -2), 1)
    pygame.draw.rect(s, (90, 88, 80), body, 1)
    label = pygame.Rect(4, 8, size - 8, max(6, size // 4))
    pygame.draw.rect(s, (165, 92, 56), label)
    pygame.draw.rect(s, (110, 60, 36), label, 1)
    pygame.draw.line(s, (220, 200, 150), (5, label.top + 2), (size - 5, label.top + 2), 1)
    pygame.draw.line(s, (130, 128, 120), (4, 5), (size - 4, 5), 1)
    _dirt_streaks(s, (80, 50, 30), count=5, seed=size * 7)
    return s


def make_water_bottle(size: int = 28) -> pygame.Surface:
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    _shadow_oval(s, size // 2, size - 3, size // 2 - 3, 3, 80)
    body = pygame.Rect(3, 5, size - 6, size - 11)
    pygame.draw.rect(s, (95, 150, 200), body, border_radius=3)
    pygame.draw.rect(s, (140, 195, 235), body.inflate(-2, -2), 1, border_radius=2)
    pygame.draw.rect(s, (40, 70, 100), body, 1, border_radius=3)
    cap = pygame.Rect(size - 5, 7, 4, size - 15)
    pygame.draw.rect(s, (50, 60, 70), cap, border_radius=1)
    pygame.draw.rect(s, (25, 30, 35), cap, 1, border_radius=1)
    label = pygame.Rect(5, 9, size - 12, max(5, size // 6))
    pygame.draw.rect(s, (220, 220, 220), label)
    pygame.draw.line(s, (60, 110, 160), (6, label.top + 2), (size - 9, label.top + 2), 1)
    _dirt_streaks(s, (40, 60, 80), count=4, seed=size * 11)
    return s


def make_medkit(size: int = 28) -> pygame.Surface:
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    _shadow_oval(s, size // 2, size - 3, size // 2 - 3, 3, 80)
    body = pygame.Rect(3, 4, size - 6, size - 8)
    pygame.draw.rect(s, (235, 235, 230), body, border_radius=2)
    pygame.draw.rect(s, (255, 255, 250), body.inflate(-2, -2), 1, border_radius=1)
    pygame.draw.rect(s, (60, 60, 60), body, 1, border_radius=2)
    cx, cy = size // 2, size // 2
    arm = max(5, size // 5)
    thick = max(3, size // 9)
    pygame.draw.rect(s, (200, 35, 35), pygame.Rect(cx - thick // 2, cy - arm, thick, arm * 2 + 1))
    pygame.draw.rect(s, (200, 35, 35), pygame.Rect(cx - arm, cy - thick // 2, arm * 2 + 1, thick))
    pygame.draw.rect(s, (140, 20, 20), pygame.Rect(cx - thick // 2, cy - arm, thick, arm * 2 + 1), 1)
    pygame.draw.rect(s, (140, 20, 20), pygame.Rect(cx - arm, cy - thick // 2, arm * 2 + 1, thick), 1)
    pygame.draw.rect(s, (80, 80, 80), pygame.Rect(cx - 3, 3, 6, 2), border_radius=1)
    _dirt_streaks(s, (160, 160, 150), count=3, seed=size * 13)
    return s


# -----------------------------------------------------------------------------
# Ammo
# -----------------------------------------------------------------------------


def make_ammo_pistol(size: int = 28) -> pygame.Surface:
    """Small cardboard box of 9mm rounds."""
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    _shadow_oval(s, size // 2, size - 3, size // 2 - 3, 3, 70)
    body = pygame.Rect(4, 7, size - 8, size - 12)
    pygame.draw.rect(s, (150, 110, 75), body, border_radius=1)
    pygame.draw.rect(s, (95, 70, 45), body, 1, border_radius=1)
    pygame.draw.line(s, (190, 150, 110), (5, 8), (size - 5, 8), 1)
    # Brass cartridges peeking out — count scales with size so the box fills up nicely.
    n = max(3, (size - 12) // 4)
    for i in range(n):
        x = 6 + i * 4
        if x + 2 >= size - 4:
            break
        pygame.draw.rect(s, (200, 165, 80), pygame.Rect(x, 4, 2, 4))
        pygame.draw.rect(s, (240, 215, 130), pygame.Rect(x, 4, 1, 4))
        pygame.draw.rect(s, (110, 85, 30), pygame.Rect(x, 4, 2, 1))
    pygame.draw.line(s, (240, 230, 200), (6, 12), (size - 7, 12), 1)
    return s


def make_ammo_shotgun(size: int = 28) -> pygame.Surface:
    """Red plastic shotgun shells in a bandolier-style row."""
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    _shadow_oval(s, size // 2, size - 3, size // 2 - 3, 3, 70)
    n = max(3, (size - 6) // 6)
    for i in range(n):
        x = 3 + i * 6
        if x + 5 > size:
            break
        shell = pygame.Rect(x, 6, 5, size - 11)
        pygame.draw.rect(s, (170, 30, 30), shell, border_radius=1)
        pygame.draw.rect(s, (110, 15, 15), shell, 1, border_radius=1)
        head = pygame.Rect(x, 6, 5, 4)
        pygame.draw.rect(s, (210, 175, 90), head)
        pygame.draw.rect(s, (110, 85, 30), head, 1)
        pygame.draw.rect(s, (60, 40, 15), pygame.Rect(x + 2, 7, 1, 1))
    return s


def make_ammo_smg(size: int = 28) -> pygame.Surface:
    """Steel SMG magazine, curved."""
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    _shadow_oval(s, size // 2, size - 3, size // 2 - 3, 3, 70)
    body = pygame.Rect(6, 3, size - 12, size - 6)
    pygame.draw.rect(s, (70, 75, 82), body, border_radius=2)
    pygame.draw.rect(s, (110, 115, 122), body.inflate(-2, -2), 1, border_radius=2)
    pygame.draw.rect(s, (25, 28, 32), body, 1, border_radius=2)
    pygame.draw.rect(s, (200, 170, 90), pygame.Rect(8, 4, size - 16, 3))
    for y in range(8, size - 5, 3):
        pygame.draw.line(s, (40, 44, 50), (7, y), (size - 8, y), 1)
    return s


def make_ammo_rifle(size: int = 28) -> pygame.Surface:
    """Stripper clip / box of rifle cartridges."""
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    _shadow_oval(s, size // 2, size - 3, size // 2 - 3, 3, 70)
    body = pygame.Rect(3, 8, size - 6, size - 13)
    pygame.draw.rect(s, (95, 75, 55), body, border_radius=1)
    pygame.draw.rect(s, (50, 38, 25), body, 1, border_radius=1)
    pygame.draw.line(s, (140, 115, 85), (4, 9), (size - 5, 9), 1)
    n = max(5, (size - 8) // 3)
    for i in range(n):
        x = 4 + i * 3
        if x + 2 >= size - 4:
            break
        pygame.draw.rect(s, (210, 175, 85), pygame.Rect(x, 3, 2, 5))
        pygame.draw.rect(s, (240, 215, 130), pygame.Rect(x, 3, 1, 5))
        pygame.draw.rect(s, (90, 90, 95), pygame.Rect(x, 3, 2, 1))
    return s


def make_ammo_sniper(size: int = 28) -> pygame.Surface:
    """Two large rifle cartridges in a velvet case."""
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    _shadow_oval(s, size // 2, size - 3, size // 2 - 3, 3, 70)
    body = pygame.Rect(2, 5, size - 4, size - 9)
    pygame.draw.rect(s, (35, 45, 60), body, border_radius=2)
    pygame.draw.rect(s, (60, 75, 95), body.inflate(-2, -2), 1, border_radius=2)
    pygame.draw.rect(s, (15, 20, 28), body, 1, border_radius=2)
    for y in (8, 14) if size > 22 else (8,):
        pygame.draw.rect(s, (220, 185, 95), pygame.Rect(4, y, size - 8, 2))
        pygame.draw.rect(s, (250, 220, 140), pygame.Rect(4, y, size - 8, 1))
        pygame.draw.rect(s, (110, 110, 115), pygame.Rect(size - 6, y, 4, 2))
        pygame.draw.rect(s, (70, 50, 20), pygame.Rect(4, y, 1, 2))
    return s


# -----------------------------------------------------------------------------
# Expedition haul (parts, power, scrap, rare tech)
# -----------------------------------------------------------------------------


def make_weapon_parts(size: int = 28) -> pygame.Surface:
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    _shadow_oval(s, size // 2, size - 3, size // 2 - 3, 3, 70)
    pygame.draw.rect(s, (120, 118, 115), pygame.Rect(4, 8, size - 8, 6), border_radius=2)
    pygame.draw.rect(s, (90, 88, 85), pygame.Rect(6, 10, size - 12, 2))
    pygame.draw.circle(s, (160, 95, 40), (size // 2 - 4, size // 2 + 2), 3)
    pygame.draw.circle(s, (70, 68, 65), (size // 2 + 5, size // 2 - 2), 2)
    pygame.draw.rect(s, (75, 78, 82), pygame.Rect(5, 4, size - 10, 3), border_radius=1)
    return s


def make_battery(size: int = 28) -> pygame.Surface:
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    _shadow_oval(s, size // 2, size - 3, size // 2 - 3, 3, 75)
    body = pygame.Rect(5, 7, size - 10, size - 14)
    pygame.draw.rect(s, (35, 38, 42), body, border_radius=3)
    pygame.draw.rect(s, (220, 200, 60), body.inflate(-4, -3))
    pygame.draw.rect(s, (180, 160, 40), body.inflate(-4, -3), 1)
    pygame.draw.rect(s, (90, 85, 40), pygame.Rect(body.centerx - 2, body.top + 2, 4, body.height - 6))
    return s


def make_scrap(size: int = 28) -> pygame.Surface:
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    _shadow_oval(s, size // 2, size - 3, size // 2 - 3, 3, 70)
    rng = random.Random(size * 13)
    for _ in range(10):
        x = rng.randint(3, size - 6)
        y = rng.randint(3, size - 6)
        w, h = rng.randint(3, 7), rng.randint(2, 5)
        pygame.draw.rect(s, (rng.randint(90, 130),) * 3, pygame.Rect(x, y, w, h))
    pygame.draw.rect(s, (60, 55, 50), pygame.Rect(4, 6, size - 8, size - 12), 1, border_radius=2)
    return s


def make_tech_module(size: int = 28) -> pygame.Surface:
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    _shadow_oval(s, size // 2, size - 3, size // 2 - 3, 3, 80)
    body = pygame.Rect(4, 5, size - 8, size - 10)
    pygame.draw.rect(s, (40, 85, 110), body, border_radius=4)
    pygame.draw.rect(s, (120, 210, 255), body.inflate(-3, -3), 1, border_radius=3)
    cx, cy = size // 2, size // 2
    pygame.draw.line(s, (200, 240, 255), (cx - 5, cy), (cx + 5, cy), 2)
    pygame.draw.line(s, (200, 240, 255), (cx, cy - 4), (cx, cy + 4), 2)
    pygame.draw.circle(s, (255, 255, 255), (cx - 3, cy - 3), 2)
    return s


# -----------------------------------------------------------------------------
# Weapons (top-down silhouettes)
# -----------------------------------------------------------------------------


def make_weapon_pistol(size: int = 38) -> pygame.Surface:
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    _shadow_oval(s, size // 2, size - 4, size // 2 - 4, 3, 70)
    cx, cy = size // 2, size // 2
    sw = max(16, size - 14)  # slide width scales
    pygame.draw.rect(s, (45, 48, 55), pygame.Rect(cx - sw // 2, cy - 3, sw, 4), border_radius=1)
    pygame.draw.rect(s, (75, 80, 90), pygame.Rect(cx - sw // 2, cy - 3, sw, 1))
    pygame.draw.rect(s, (40, 30, 25), pygame.Rect(cx - 3, cy + 1, 5, 7), border_radius=1)
    pygame.draw.rect(s, (40, 45, 50), pygame.Rect(cx - 4, cy + 1, 7, 3), 1)
    pygame.draw.rect(s, (15, 18, 22), pygame.Rect(cx - sw // 2, cy - 3, sw, 4), 1, border_radius=1)
    pygame.draw.rect(s, (10, 8, 6), pygame.Rect(cx - 3, cy + 1, 5, 7), 1, border_radius=1)
    return s


def make_weapon_shotgun(size: int = 42) -> pygame.Surface:
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    _shadow_oval(s, size // 2, size - 4, size // 2 - 4, 3, 80)
    cx, cy = size // 2, size // 2
    pygame.draw.rect(s, (55, 55, 60), pygame.Rect(2, cy - 2, size - 10, 4), border_radius=1)
    pygame.draw.rect(s, (85, 85, 92), pygame.Rect(2, cy - 2, size - 10, 1))
    pygame.draw.rect(s, (20, 20, 25), pygame.Rect(2, cy - 2, size - 10, 4), 1, border_radius=1)
    pygame.draw.rect(s, (95, 65, 35), pygame.Rect(7, cy - 1, 6, 5), border_radius=1)
    pygame.draw.rect(s, (50, 30, 15), pygame.Rect(7, cy - 1, 6, 5), 1, border_radius=1)
    pygame.draw.rect(s, (80, 55, 30), pygame.Rect(size - 10, cy - 1, 7, 5), border_radius=1)
    pygame.draw.rect(s, (40, 25, 10), pygame.Rect(size - 10, cy - 1, 7, 5), 1, border_radius=1)
    pygame.draw.rect(s, (200, 60, 40), pygame.Rect(3, cy - 3, 1, 1))
    return s


def make_weapon_smg(size: int = 38) -> pygame.Surface:
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    _shadow_oval(s, size // 2, size - 4, size // 2 - 4, 3, 80)
    cx, cy = size // 2, size // 2
    pygame.draw.rect(s, (50, 52, 58), pygame.Rect(4, cy - 2, size - 8, 4), border_radius=1)
    pygame.draw.rect(s, (75, 78, 86), pygame.Rect(4, cy - 2, size - 8, 1))
    pygame.draw.rect(s, (18, 20, 24), pygame.Rect(4, cy - 2, size - 8, 4), 1, border_radius=1)
    pygame.draw.rect(s, (30, 32, 38), pygame.Rect(0, cy - 1, 5, 2))
    pygame.draw.rect(s, (10, 10, 14), pygame.Rect(0, cy - 1, 5, 2), 1)
    pygame.draw.rect(s, (60, 60, 66), pygame.Rect(cx - 3, cy + 2, 5, 6), border_radius=1)
    pygame.draw.rect(s, (15, 15, 18), pygame.Rect(cx - 3, cy + 2, 5, 6), 1, border_radius=1)
    pygame.draw.rect(s, (45, 45, 50), pygame.Rect(size - 5, cy - 1, 4, 3))
    pygame.draw.rect(s, (12, 14, 18), pygame.Rect(size - 5, cy - 1, 4, 3), 1)
    return s


def make_weapon_rifle(size: int = 44) -> pygame.Surface:
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    _shadow_oval(s, size // 2, size - 4, size // 2 - 4, 3, 90)
    cx, cy = size // 2, size // 2
    pygame.draw.rect(s, (45, 48, 52), pygame.Rect(2, cy - 2, size - 6, 4), border_radius=1)
    pygame.draw.rect(s, (75, 78, 84), pygame.Rect(2, cy - 2, size - 6, 1))
    pygame.draw.rect(s, (15, 16, 20), pygame.Rect(2, cy - 2, size - 6, 4), 1, border_radius=1)
    pygame.draw.rect(s, (60, 60, 66), pygame.Rect(cx - 2, cy + 2, 6, 6), border_radius=1)
    pygame.draw.rect(s, (15, 15, 20), pygame.Rect(cx - 2, cy + 2, 6, 6), 1, border_radius=1)
    pygame.draw.rect(s, (35, 38, 42), pygame.Rect(size - 8, cy - 1, 6, 4), border_radius=1)
    pygame.draw.rect(s, (10, 12, 16), pygame.Rect(size - 8, cy - 1, 6, 4), 1, border_radius=1)
    pygame.draw.rect(s, (180, 180, 185), pygame.Rect(5, cy - 3, 1, 2))
    pygame.draw.rect(s, (45, 48, 52), pygame.Rect(cx - 4, cy - 4, 8, 2))
    pygame.draw.rect(s, (15, 15, 20), pygame.Rect(cx - 4, cy - 4, 8, 2), 1)
    return s


def make_weapon_sniper(size: int = 50) -> pygame.Surface:
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    _shadow_oval(s, size // 2, size - 4, size // 2 - 4, 3, 95)
    cx, cy = size // 2, size // 2
    pygame.draw.rect(s, (40, 42, 46), pygame.Rect(1, cy - 2, size - 8, 4), border_radius=1)
    pygame.draw.rect(s, (75, 78, 84), pygame.Rect(1, cy - 2, size - 8, 1))
    pygame.draw.rect(s, (12, 14, 18), pygame.Rect(1, cy - 2, size - 8, 4), 1, border_radius=1)
    pygame.draw.rect(s, (25, 25, 30), pygame.Rect(0, cy - 2, 4, 4))
    pygame.draw.rect(s, (10, 10, 12), pygame.Rect(0, cy - 2, 4, 4), 1)
    scope_x = cx - 6
    pygame.draw.rect(s, (25, 25, 30), pygame.Rect(scope_x, cy - 5, 14, 3), border_radius=1)
    pygame.draw.rect(s, (10, 10, 14), pygame.Rect(scope_x, cy - 5, 14, 3), 1, border_radius=1)
    pygame.draw.rect(s, (60, 60, 70), pygame.Rect(scope_x, cy - 4, 14, 1))
    pygame.draw.rect(s, (180, 180, 200), pygame.Rect(scope_x + 1, cy - 4, 1, 1))
    pygame.draw.rect(s, (75, 78, 82), pygame.Rect(cx + 2, cy + 2, 4, 2))
    pygame.draw.rect(s, (15, 16, 20), pygame.Rect(cx + 2, cy + 2, 4, 2), 1)
    pygame.draw.rect(s, (85, 60, 35), pygame.Rect(size - 10, cy - 1, 9, 4), border_radius=1)
    pygame.draw.rect(s, (45, 28, 12), pygame.Rect(size - 10, cy - 1, 9, 4), 1, border_radius=1)
    return s


# -----------------------------------------------------------------------------
# Public builder
# -----------------------------------------------------------------------------


def build_loot_sprites(tile_size: int = 32) -> Dict[str, pygame.Surface]:
    """Returns mapping of inventory ItemId.value -> pygame.Surface.

    Sprites are sized noticeably larger than the underlying collision rect
    (~22 px) so items read at a glance on the world map. Weapons are wider
    rectangles. Sizes scale with the tile size for art-style consistency.
    """
    s_small = max(28, tile_size - 2)
    s_weapon = max(38, tile_size + 8)
    sprites: Dict[str, pygame.Surface] = {
        "food": make_food_can(s_small),
        "water": make_water_bottle(s_small),
        "medkit": make_medkit(s_small),
        "ammo_pistol": make_ammo_pistol(s_small),
        "ammo_shotgun": make_ammo_shotgun(s_small),
        "ammo_smg": make_ammo_smg(s_small),
        "ammo_rifle": make_ammo_rifle(s_small),
        "ammo_sniper": make_ammo_sniper(s_small),
        "weapon_pistol": make_weapon_pistol(s_weapon),
        "weapon_shotgun": make_weapon_shotgun(s_weapon + 4),
        "weapon_smg": make_weapon_smg(s_weapon),
        "weapon_rifle": make_weapon_rifle(s_weapon + 6),
        "weapon_sniper": make_weapon_sniper(s_weapon + 12),
        "weapon_parts": make_weapon_parts(s_small),
        "battery": make_battery(s_small),
        "scrap": make_scrap(s_small),
        "tech_module": make_tech_module(s_small),
    }
    return sprites


# -----------------------------------------------------------------------------
# Cached glow halos per item kind (so we don't rebuild every frame).
# -----------------------------------------------------------------------------


_GLOW_CACHE: Dict[Tuple[int, int, int, int], pygame.Surface] = {}


def _make_glow(diameter: int, color: Tuple[int, int, int], strength: int = 110) -> pygame.Surface:
    """Soft radial halo. Cached by (diameter, r, g, b)."""
    key = (diameter, color[0], color[1], color[2])
    cached = _GLOW_CACHE.get(key)
    if cached is not None:
        return cached
    surf = pygame.Surface((diameter, diameter), pygame.SRCALPHA)
    cx, cy = diameter // 2, diameter // 2
    max_r = diameter // 2
    for r in range(max_r, 0, -1):
        t = 1.0 - r / max_r
        a = int(strength * (t ** 2.2))
        pygame.draw.circle(surf, (color[0], color[1], color[2], a), (cx, cy), r)
    _GLOW_CACHE[key] = surf
    return surf


# Per-category halo color so the player can tell ammo / consumables / weapons
# apart at a distance.
_GLOW_PALETTE = {
    "food": (250, 200, 110),
    "water": (110, 200, 250),
    "medkit": (250, 110, 110),
    "ammo": (255, 220, 130),
    "weapon": (180, 220, 255),
    "scrap": (200, 150, 90),
    "battery": (255, 230, 80),
    "tech": (100, 220, 255),
    "parts": (255, 160, 90),
}


def loot_glow_color(item_id: str) -> Tuple[int, int, int]:
    if item_id == "food":
        return _GLOW_PALETTE["food"]
    if item_id == "water":
        return _GLOW_PALETTE["water"]
    if item_id == "medkit":
        return _GLOW_PALETTE["medkit"]
    if item_id.startswith("weapon_"):
        return _GLOW_PALETTE["weapon"]
    if item_id == "scrap":
        return _GLOW_PALETTE["scrap"]
    if item_id == "battery":
        return _GLOW_PALETTE["battery"]
    if item_id == "tech_module":
        return _GLOW_PALETTE["tech"]
    if item_id == "weapon_parts":
        return _GLOW_PALETTE["parts"]
    return _GLOW_PALETTE["ammo"]


def loot_glow_surface(diameter: int, item_id: str) -> pygame.Surface:
    return _make_glow(diameter, loot_glow_color(item_id), strength=110)
