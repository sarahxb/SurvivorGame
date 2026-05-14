"""
Tile-based map: floor textures, wall variants, decorative / blocking objects.
Uses SpriteAtlas when provided; otherwise solid colors (fallback).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, List, Optional

import pygame

if TYPE_CHECKING:
    from sprite_atlas import SpriteAtlas

# Floor tile ids (index into atlas.floor_tiles)
FLOOR_GRASS = 0
FLOOR_CONCRETE = 1
FLOOR_CRACKED = 2

# Wall: 0 = none, else variant 1..3 maps to atlas index 0..2
WALL_NONE = 0
WALL_BRICK = 1
WALL_RUIN = 2
WALL_CONCRETE = 3


@dataclass
class MapObject:
    """Static prop: crate, car, barrier — drawn in world space, optional collision."""

    rect: pygame.Rect
    sprite_key: str
    blocks: bool = True

    def draw(self, surface: pygame.Surface, camera, atlas: Optional["SpriteAtlas"]) -> None:
        sx, sy = camera.world_to_screen(self.rect.x, self.rect.y)
        r = pygame.Rect(sx, sy, self.rect.width, self.rect.height)
        if atlas:
            spr = atlas.objects.get(self.sprite_key)
            if spr is not None:
                surface.blit(spr, (sx, sy))
                return
        if self.sprite_key == "car":
            pygame.draw.rect(surface, (50, 54, 58), r, border_radius=4)
        elif self.sprite_key == "crate":
            pygame.draw.rect(surface, (110, 78, 48), r, border_radius=2)
        elif self.sprite_key == "barrier":
            pygame.draw.rect(surface, (88, 92, 98), r, border_radius=2)
        elif self.sprite_key == "locker":
            pygame.draw.rect(surface, (52, 58, 72), r, border_radius=3)
            pygame.draw.rect(surface, (34, 38, 48), r.inflate(-8, -10), border_radius=2)
            pygame.draw.line(surface, (90, 98, 118), (sx + 10, sy + r.height // 2), (sx + r.width - 10, sy + r.height // 2), 1)
        elif self.sprite_key == "shelf_unit":
            pygame.draw.rect(surface, (74, 62, 48), r, border_radius=2)
            for k in range(3):
                yy = sy + 4 + k * (r.height // 4)
                pygame.draw.line(surface, (52, 44, 36), (sx + 4, yy), (sx + r.width - 4, yy), 1)
        elif self.sprite_key == "medkit_station":
            pygame.draw.rect(surface, (48, 92, 86), r, border_radius=4)
            pygame.draw.rect(surface, (28, 62, 56), r.inflate(-6, -8), border_radius=2)
            cx, cy = sx + r.width // 2, sy + r.height // 2
            pygame.draw.rect(surface, (220, 90, 90), pygame.Rect(cx - 5, cy - 2, 10, 4), border_radius=1)
        elif self.sprite_key == "radio_set":
            pygame.draw.rect(surface, (42, 46, 56), r, border_radius=3)
            pygame.draw.circle(surface, (28, 32, 40), (sx + r.width // 2, sy + r.height // 2), min(r.w, r.h) // 4)
        elif self.sprite_key == "debris":
            pygame.draw.rect(surface, (72, 70, 66), r, border_radius=2)
        else:
            pygame.draw.polygon(
                surface,
                (72, 74, 78),
                [(sx + 4, sy + r.height), (sx + r.width // 2, sy + 2), (sx + r.width - 4, sy + r.height)],
            )


class TileMap:
    def __init__(
        self,
        floor: List[List[int]],
        walls: List[List[int]],
        tile_size: int,
        atlas: Optional["SpriteAtlas"] = None,
        objects: Optional[List[MapObject]] = None,
    ) -> None:
        self.tile_size = tile_size
        self.floor = floor
        self.walls = walls
        self.rows = len(floor)
        self.cols = len(floor[0]) if self.rows else 0
        self.pixel_width = self.cols * tile_size
        self.pixel_height = self.rows * tile_size
        self.atlas = atlas
        self.objects = objects or []
        self._wall_rects: Optional[List[pygame.Rect]] = None
        self._object_block_rects: Optional[List[pygame.Rect]] = None

    def get_wall_rects(self) -> List[pygame.Rect]:
        if self._wall_rects is None:
            rects: List[pygame.Rect] = []
            ts = self.tile_size
            for r in range(self.rows):
                for c in range(self.cols):
                    if self.walls[r][c] != WALL_NONE:
                        rects.append(pygame.Rect(c * ts, r * ts, ts, ts))
            for o in self.objects:
                if o.blocks:
                    rects.append(o.rect.copy())
            self._wall_rects = rects
        return self._wall_rects

    def is_solid_tile(self, col: int, row: int) -> bool:
        if row < 0 or col < 0 or row >= self.rows or col >= self.cols:
            return True
        return self.walls[row][col] != WALL_NONE

    def in_bounds_pixel(self, x: float, y: float) -> bool:
        return 0 <= x < self.pixel_width and 0 <= y < self.pixel_height

    def get_floor_at(self, x: float, y: float) -> int:
        """Floor tile id at world pixel position."""
        ts = self.tile_size
        c, r = int(x // ts), int(y // ts)
        if r < 0 or c < 0 or r >= self.rows or c >= self.cols:
            return FLOOR_CONCRETE
        return self.floor[r][c]

    def draw(self, surface: pygame.Surface, camera) -> None:
        self.draw_tile_layers(surface, camera)
        self.draw_objects(surface, camera)

    def draw_tile_layers(self, surface: pygame.Surface, camera) -> None:
        """Floor + wall tiles only (objects drawn separately for depth sorting)."""
        ts = self.tile_size
        view = surface.get_rect()
        for r in range(self.rows):
            for c in range(self.cols):
                wx = c * ts
                wy = r * ts
                sx, sy = camera.world_to_screen(wx, wy)
                rect = pygame.Rect(sx, sy, ts, ts)
                if not view.colliderect(rect.inflate(8, 8)):
                    continue
                fid = self.floor[r][c] % 3
                wid = self.walls[r][c]

                if self.atlas:
                    if wid == WALL_NONE:
                        surface.blit(self.atlas.floor_tiles[fid], (sx, sy))
                    else:
                        surface.blit(self.atlas.floor_tiles[fid], (sx, sy))
                        wi = (wid - 1) % len(self.atlas.wall_tiles)
                        surface.blit(self.atlas.wall_tiles[wi], (sx, sy))
                else:
                    if wid == WALL_NONE:
                        pygame.draw.rect(surface, (48, 56, 68), rect)
                        pygame.draw.rect(surface, (38, 44, 54), rect, 1)
                    else:
                        pygame.draw.rect(surface, (78, 86, 102), rect)
                        pygame.draw.line(surface, (100, 110, 125), (sx, sy), (sx + ts, sy), 2)

    def draw_objects(self, surface: pygame.Surface, camera) -> None:
        for obj in sorted(self.objects, key=lambda o: o.rect.centery):
            obj.draw(surface, camera, self.atlas)


def default_arena_map(atlas: Optional["SpriteAtlas"] = None) -> TileMap:
    """Larger ruined yard: mixed floor, wall variants, props."""
    cols, rows = 48, 32
    import random

    floor: List[List[int]] = []
    walls: List[List[int]] = []
    for r in range(rows):
        fr = []
        wr = []
        for c in range(cols):
            if r == 0 or r == rows - 1 or c == 0 or c == cols - 1:
                fr.append(FLOOR_CONCRETE)
                wr.append(WALL_BRICK if (c + r) % 3 else WALL_CONCRETE)
            else:
                n = random.random()
                if n < 0.55:
                    fr.append(FLOOR_GRASS)
                elif n < 0.85:
                    fr.append(FLOOR_CONCRETE)
                else:
                    fr.append(FLOOR_CRACKED)
                wr.append(WALL_NONE)
        floor.append(fr)
        walls.append(wr)

    # Interior ruins
    def fill_wall(r0: int, r1: int, c0: int, c1: int, variant: int) -> None:
        for r in range(r0, r1):
            for c in range(c0, c1):
                walls[r][c] = variant
                floor[r][c] = FLOOR_CRACKED

    fill_wall(5, 20, 8, 12, WALL_RUIN)
    fill_wall(10, 24, 28, 32, WALL_BRICK)
    for c in range(18, 30):
        walls[8][c] = WALL_CONCRETE
        floor[8][c] = FLOOR_CONCRETE
    for c in range(18, 30):
        walls[rows - 9][c] = WALL_CONCRETE
        floor[rows - 9][c] = FLOOR_CONCRETE

    ts = 32
    objs: List[MapObject] = []
    # Crates / barriers / debris / burned cars (positions in pixel space)
    placements = [
        (5 * ts + 4, 6 * ts + 4, "crate"),
        (6 * ts + 2, 14 * ts, "crate"),
        (34 * ts, 12 * ts, "car"),
        (20 * ts, 18 * ts, "barrier"),
        (22 * ts, 20 * ts, "debris"),
        (15 * ts, 24 * ts, "crate"),
        (38 * ts, 22 * ts, "debris"),
    ]
    for x, y, key in placements:
        if key == "car":
            w, h = int(ts * 1.8), ts
        elif key == "barrier":
            w, h = ts * 2, ts // 2
        elif key == "debris":
            w, h = ts, ts // 2
        else:
            w, h = ts, ts
        if atlas and key in atlas.objects:
            surf = atlas.objects[key]
            w, h = surf.get_width(), surf.get_height()
        objs.append(MapObject(pygame.Rect(x, y, w, h), key, blocks=key != "debris"))

    return TileMap(floor, walls, tile_size=ts, atlas=atlas, objects=objs)
