"""
Sprite atlas: loads from AssetManager folder layout, then legacy assets/sprites/,
then procedural pixel-art fallbacks. All file art uses nearest-neighbor scaling.
"""

from __future__ import annotations

import math
import os
import random
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple

import pygame

from loot_sprites import build_loot_sprites

if TYPE_CHECKING:
    from asset_manager import AssetManager


def _try_load_disk(path: str, size: Tuple[int, int]) -> Optional[pygame.Surface]:
    if not os.path.isfile(path):
        return None
    try:
        img = pygame.image.load(path).convert_alpha()
        if img.get_size() != size:
            img = pygame.transform.scale(img, size)
        return img
    except pygame.error:
        return None


def _noise_color(base: Tuple[int, int, int], jitter: int = 18) -> Tuple[int, int, int]:
    return (
        max(0, min(255, base[0] + random.randint(-jitter, jitter))),
        max(0, min(255, base[1] + random.randint(-jitter, jitter))),
        max(0, min(255, base[2] + random.randint(-jitter, jitter))),
    )


def _make_floor_grass(ts: int) -> pygame.Surface:
    s = pygame.Surface((ts, ts), pygame.SRCALPHA)
    c1, c2 = (42, 92, 48), (32, 78, 40)
    s.fill(c1)
    for _ in range(28):
        x, y = random.randint(0, ts - 1), random.randint(0, ts - 1)
        pygame.draw.circle(s, _noise_color(c2, 25), (x, y), random.randint(0, 2))
    pygame.draw.line(s, (28, 62, 34), (0, ts - 1), (ts, 0), 1)
    return s


def _make_floor_concrete(ts: int) -> pygame.Surface:
    s = pygame.Surface((ts, ts), pygame.SRCALPHA)
    s.fill((88, 90, 95))
    for _ in range(40):
        x, y = random.randint(0, ts - 1), random.randint(0, ts - 1)
        pygame.draw.rect(s, (random.randint(75, 100),) * 3, (x, y, 1, 1))
    pygame.draw.rect(s, (65, 67, 72), (0, 0, ts, ts), 1)
    return s


def _make_floor_cracked(ts: int) -> pygame.Surface:
    base = _make_floor_concrete(ts)
    dark = (45, 46, 50)
    for _ in range(3):
        x0, y0 = random.randint(2, ts - 3), random.randint(2, ts - 3)
        x1, y1 = x0 + random.randint(-8, 8), y0 + random.randint(-8, 8)
        pygame.draw.line(base, dark, (x0, y0), (x1, y1), 2)
    return base


def _make_wall_brick(ts: int) -> pygame.Surface:
    s = pygame.Surface((ts, ts), pygame.SRCALPHA)
    s.fill((96, 72, 62))
    rows = 3
    bh = ts // rows
    for r in range(rows):
        offset = (r % 2) * (ts // 4)
        y = r * bh
        x = -offset
        while x < ts + ts // 2:
            pygame.draw.rect(s, (110, 84, 72), (x, y, ts // 2 - 2, bh - 2))
            pygame.draw.rect(s, (70, 54, 46), (x, y, ts // 2 - 2, bh - 2), 1)
            x += ts // 2
    pygame.draw.line(s, (130, 110, 98), (0, 0), (ts, 0), 2)
    return s


def _make_wall_ruin(ts: int) -> pygame.Surface:
    s = _make_wall_brick(ts)
    for _ in range(10):
        pygame.draw.rect(s, (55, 52, 58), (random.randint(0, ts - 4), random.randint(0, ts - 4), 4, 4))
    pygame.draw.line(s, (40, 40, 44), (0, ts // 2), (ts, ts // 3), 2)
    return s


def _make_wall_concrete(ts: int) -> pygame.Surface:
    s = pygame.Surface((ts, ts), pygame.SRCALPHA)
    s.fill((105, 108, 115))
    pygame.draw.rect(s, (85, 88, 94), (2, 2, ts - 4, ts - 4), 2)
    pygame.draw.line(s, (130, 132, 138), (0, 0), (ts, 0), 2)
    for _ in range(12):
        pygame.draw.circle(s, (90, 92, 98), (random.randint(2, ts - 2), random.randint(2, ts - 2)), 1)
    return s


def _draw_topdown_human(surf: pygame.Surface, shirt: Tuple[int, int, int], skin: Tuple[int, int, int]) -> None:
    w, h = surf.get_size()
    cx, cy = w // 2, h // 2
    pygame.draw.ellipse(surf, shirt, (4, 6, w - 8, h - 10))
    pygame.draw.circle(surf, skin, (cx, cy - 2), 5)
    pygame.draw.rect(surf, (40, 40, 48), (cx + 4, cy, 12, 4), border_radius=2)


def _make_player_frame(frame: int, ts: int = 40) -> pygame.Surface:
    s = pygame.Surface((ts, ts), pygame.SRCALPHA)
    phase = (frame % 4) * 0.25 * math.pi
    off = int(2 * math.sin(phase))
    _draw_topdown_human(s, (58, 110, 190), (230, 200, 175))
    pygame.draw.rect(s, (35, 70, 120), (ts // 2 - 6 + off, ts // 2 + 6, 5, 10), border_radius=2)
    pygame.draw.rect(s, (35, 70, 120), (ts // 2 + 1 - off, ts // 2 + 6, 5, 10), border_radius=2)
    return s


def _make_zombie_frame(z: int, frame: int, dying: bool, ts: int = 36) -> pygame.Surface:
    s = pygame.Surface((ts, ts), pygame.SRCALPHA)
    greens = [(70, 120, 65), (55, 140, 75), (45, 90, 55)]
    shirt = greens[z % 3]
    if z == 2:
        pygame.draw.ellipse(s, shirt, (2, 4, ts - 4, ts - 6))
    else:
        pygame.draw.ellipse(s, shirt, (4, 6, ts - 8, ts - 10))
    pygame.draw.circle(s, (160, 190, 140), (ts // 2, ts // 2 - 2), 5)
    pygame.draw.circle(s, (35, 20, 22), (ts // 2 - 2, ts // 2 - 3), 2)
    pygame.draw.circle(s, (35, 20, 22), (ts // 2 + 2, ts // 2 - 3), 2)
    phase = frame * 0.4
    off = int(1.5 * math.sin(phase)) if not dying else frame * 2
    if dying:
        pygame.draw.line(s, (120, 140, 110), (ts // 2, ts // 2), (ts // 2 + 6 + frame, ts - 4), 3)
    else:
        pygame.draw.rect(s, (40, 70, 40), (ts // 2 - 6 + off, ts // 2 + 6, 4, 8), border_radius=2)
        pygame.draw.rect(s, (40, 70, 40), (ts // 2 + 2 - off, ts // 2 + 6, 4, 8), border_radius=2)
    return s


def _make_bullet(w: int, h: int) -> pygame.Surface:
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.ellipse(s, (255, 230, 140), (0, 0, w, h))
    pygame.draw.ellipse(s, (255, 255, 220), (1, 1, w - 2, h - 2))
    return s


def _make_crate(ts: int) -> pygame.Surface:
    s = pygame.Surface((ts, ts), pygame.SRCALPHA)
    pygame.draw.rect(s, (120, 86, 52), (0, 0, ts, ts), border_radius=3)
    pygame.draw.rect(s, (90, 62, 40), (0, 0, ts, ts), 2, border_radius=3)
    pygame.draw.line(s, (70, 50, 34), (4, ts // 2), (ts - 4, ts // 2), 2)
    return s


def _make_car(ts: int) -> pygame.Surface:
    s = pygame.Surface((int(ts * 1.8), ts), pygame.SRCALPHA)
    pygame.draw.rect(s, (55, 58, 62), (0, 6, s.get_width(), ts - 12), border_radius=6)
    pygame.draw.rect(s, (35, 38, 42), (4, 10, s.get_width() - 8, ts - 20), border_radius=4)
    pygame.draw.circle(s, (25, 25, 28), (14, ts - 6), 5)
    pygame.draw.circle(s, (25, 25, 28), (s.get_width() - 14, ts - 6), 5)
    pygame.draw.rect(s, (80, 30, 25), (8, 4, s.get_width() - 16, 8), border_radius=2)
    return s


def _make_barrier(ts: int) -> pygame.Surface:
    s = pygame.Surface((ts * 2, ts // 2), pygame.SRCALPHA)
    pygame.draw.rect(s, (90, 95, 100), s.get_rect(), border_radius=2)
    pygame.draw.rect(s, (60, 64, 70), s.get_rect(), 2, border_radius=2)
    for x in range(4, s.get_width(), 10):
        pygame.draw.line(s, (50, 54, 58), (x, 2), (x, s.get_height() - 2), 2)
    return s


def _make_debris(ts: int) -> pygame.Surface:
    s = pygame.Surface((ts, ts // 2), pygame.SRCALPHA)
    pygame.draw.polygon(s, (70, 72, 76), [(2, 10), (12, 2), (22, 8), (18, 14), (4, 14)])
    pygame.draw.polygon(s, (50, 52, 56), [(6, 12), (16, 6), (24, 14)], 1)
    return s


class SpriteAtlas:
    """Tiles, actors, props — fed by AssetManager when available."""

    def __init__(
        self,
        assets_dir: str,
        tile_size: int = 32,
        assets: Optional["AssetManager"] = None,
    ) -> None:
        self.assets_dir = assets_dir
        self.sprite_dir = os.path.join(assets_dir, "sprites")
        self.tile_size = tile_size
        self.assets = assets
        self.floor_tiles: List[pygame.Surface] = []
        self.wall_tiles: List[pygame.Surface] = []
        self.player_walk: List[pygame.Surface] = []
        self.zombie_walk: Dict[Tuple[int, int], pygame.Surface] = {}
        self.zombie_death: Dict[Tuple[int, int], pygame.Surface] = {}
        self.bullet: pygame.Surface = pygame.Surface((1, 1), pygame.SRCALPHA)
        self.objects: Dict[str, pygame.Surface] = {}
        # item_id (inventory.ItemId.value) -> sprite for world loot pickups
        self.loot: Dict[str, pygame.Surface] = {}
        self._build()

    def _path_legacy(self, name: str) -> str:
        return os.path.join(self.sprite_dir, name)

    def _am_img(self, rel: str, size: Tuple[int, int]) -> Optional[pygame.Surface]:
        if not self.assets:
            return None
        return self.assets.image_scaled(rel, size) or self.assets.image(rel)

    def _build(self) -> None:
        ts = self.tile_size
        am = self.assets

        floor_specs = [
            ("tiles/floor_grass.png", "tiles/floor_0.png", _make_floor_grass),
            ("tiles/floor_concrete.png", "tiles/floor_1.png", _make_floor_concrete),
            ("tiles/floor_cracked.png", "tiles/floor_2.png", _make_floor_cracked),
        ]
        for primary, legacy, gen in floor_specs:
            surf = None
            if am:
                surf = self._am_img(primary, (ts, ts)) or self._am_img(legacy, (ts, ts))
            if surf is None:
                surf = _try_load_disk(self._path_legacy(os.path.basename(legacy)), (ts, ts))
            self.floor_tiles.append(surf if surf else gen(ts))

        wall_specs = [
            ("tiles/wall_brick.png", "tiles/wall_0.png", _make_wall_brick),
            ("tiles/wall_ruin.png", "tiles/wall_1.png", _make_wall_ruin),
            ("tiles/wall_concrete.png", "tiles/wall_2.png", _make_wall_concrete),
        ]
        for primary, legacy, gen in wall_specs:
            surf = None
            if am:
                surf = self._am_img(primary, (ts, ts)) or self._am_img(legacy, (ts, ts))
            if surf is None:
                surf = _try_load_disk(self._path_legacy(os.path.basename(legacy)), (ts, ts))
            self.wall_tiles.append(surf if surf else gen(ts))

        pw = 40
        for f in range(4):
            surf = None
            if am:
                surf = self._am_img(f"player/walk_{f}.png", (pw, pw)) or self._am_img(f"player/walk_{f}.webp", (pw, pw))
            if surf is None:
                surf = _try_load_disk(self._path_legacy(f"player_walk_{f}.png"), (pw, pw))
            self.player_walk.append(surf if surf else _make_player_frame(f, pw))

        if am:
            strip = am.sheet_strip_horizontal("player/walk_sheet.png", pw, pw)
            if strip and len(strip) >= 4:
                self.player_walk = strip[:4]

        for ztype in range(3):
            for f in range(4):
                key = (ztype, f)
                surf = None
                if am:
                    surf = self._am_img(f"enemies/z{ztype}_walk_{f}.png", (36, 36))
                if surf is None:
                    surf = _try_load_disk(self._path_legacy(f"z{ztype}_walk_{f}.png"), (36, 36))
                self.zombie_walk[key] = surf if surf else _make_zombie_frame(ztype, f, False, 36)
            for f in range(4):
                key = (ztype, f)
                surf = None
                if am:
                    surf = self._am_img(f"enemies/z{ztype}_death_{f}.png", (36, 36))
                if surf is None:
                    surf = _try_load_disk(self._path_legacy(f"z{ztype}_death_{f}.png"), (36, 36))
                self.zombie_death[key] = surf if surf else _make_zombie_frame(ztype, f, True, 36)

        bw, bh = 8, 8
        bl = None
        if am:
            bl = self._am_img("objects/bullet.png", (bw, bh)) or self._am_img("tiles/bullet.png", (bw, bh))
        if bl is None:
            bl = _try_load_disk(self._path_legacy("bullet.png"), (bw, bh))
        self.bullet = bl if bl else _make_bullet(bw, bh)

        obj_specs = {
            "crate": ("objects/crate.png", (ts, ts), _make_crate),
            "car": ("objects/car.png", (int(ts * 1.8), ts), _make_car),
            "barrier": ("objects/barrier.png", (ts * 2, ts // 2), _make_barrier),
            "debris": ("objects/debris.png", (ts, ts // 2), _make_debris),
        }
        for key, (rel, size, gen) in obj_specs.items():
            surf = self._am_img(rel, size) if am else None
            if surf is None:
                surf = _try_load_disk(self._path_legacy(f"{key}.png"), size)
            self.objects[key] = surf if surf else gen(ts)

        if am:
            door = am.image("objects/chamber_door.png")
            if door:
                self.objects["chamber_door"] = door

        # Loot pickup sprites (detailed pixel-art icons per item id).
        self.loot = build_loot_sprites(tile_size=ts)

    def loot_sprite(self, item_id: str) -> Optional[pygame.Surface]:
        return self.loot.get(item_id)

    def player_sprite(self, frame: int) -> pygame.Surface:
        return self.player_walk[frame % len(self.player_walk)]

    def zombie_sprite(self, ztype: int, frame: int, dying: bool) -> pygame.Surface:
        f = frame % 4
        if dying:
            return self.zombie_death.get((ztype, f), self.zombie_death[(ztype, 0)])
        return self.zombie_walk.get((ztype, f), self.zombie_walk[(ztype, 0)])


def make_radial_light_texture(diameter: int) -> pygame.Surface:
    surf = pygame.Surface((diameter, diameter), pygame.SRCALPHA)
    cx, cy = diameter // 2, diameter // 2
    max_r = diameter // 2
    for r in range(max_r, 0, -2):
        t = 1.0 - r / max_r
        a = int(70 * (t**1.35))
        pygame.draw.circle(surf, (255, 245, 220, a), (cx, cy), r)
    return surf
