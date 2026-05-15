"""
Bullets: configurable speed/damage, optional sprite from atlas, trail interval per weapon.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Optional

import pygame

if TYPE_CHECKING:
    from map import TileMap
    from sprite_atlas import SpriteAtlas


class Bullet:
    __slots__ = (
        "rect",
        "vx",
        "vy",
        "damage",
        "alive",
        "_trail_timer",
        "trail_interval",
        "_sprite",
        "weapon_id",
    )

    SIZE = 8

    def __init__(
        self,
        x: float,
        y: float,
        direction_rad: float,
        damage: int = 12,
        speed: float = 760.0,
        trail_interval: float = 0.022,
        atlas: Optional["SpriteAtlas"] = None,
        weapon_id: Optional[str] = None,
    ) -> None:
        half = self.SIZE // 2
        self.rect = pygame.Rect(int(x - half), int(y - half), self.SIZE, self.SIZE)
        self.vx = math.cos(direction_rad) * speed
        self.vy = math.sin(direction_rad) * speed
        self.damage = damage
        self.alive = True
        self._trail_timer = 0.0
        self.trail_interval = trail_interval
        self._sprite = atlas.bullet if atlas else None
        self.weapon_id = weapon_id or ""

    def update(self, dt: float, tile_map: "TileMap") -> None:
        if not self.alive:
            return
        self.rect.x += int(round(self.vx * dt))
        self.rect.y += int(round(self.vy * dt))
        cx = self.rect.centerx
        cy = self.rect.centery
        if cx < 0 or cy < 0 or cx >= tile_map.pixel_width or cy >= tile_map.pixel_height:
            self.alive = False
            return
        ts = tile_map.tile_size
        col, row = int(cx // ts), int(cy // ts)
        if tile_map.is_solid_tile(col, row):
            self.alive = False

    def draw(self, surface: pygame.Surface, camera) -> None:
        if not self.alive:
            return
        sx, sy = camera.world_to_screen(self.rect.x, self.rect.y)
        if self._sprite:
            surface.blit(self._sprite, (sx, sy))
        else:
            pygame.draw.rect(surface, (255, 230, 140), pygame.Rect(sx, sy, self.rect.width, self.rect.height))
            pygame.draw.rect(surface, (255, 255, 220), pygame.Rect(sx, sy, self.rect.width, self.rect.height), 1)

    def should_emit_trail(self, dt: float) -> bool:
        self._trail_timer += dt
        if self._trail_timer >= self.trail_interval:
            self._trail_timer = 0.0
            return True
        return False

    @property
    def center(self) -> pygame.math.Vector2:
        return pygame.math.Vector2(self.rect.centerx, self.rect.centery)
