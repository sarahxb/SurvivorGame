"""
AABB collision helpers for the top-down shooter.
Used for player/walls, bullets/enemies, and enemies/player.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Iterable

import pygame

from map import WALL_NONE

if TYPE_CHECKING:
    from map import TileMap


def rects_overlap(a: pygame.Rect, b: pygame.Rect) -> bool:
    """True if two axis-aligned rectangles intersect."""
    return a.colliderect(b)


def _collect_solid_rects_near(
    rect: pygame.Rect,
    tile_map: TileMap,
    pad: int = 8,
) -> list[pygame.Rect]:
    """Wall tiles + blocking objects overlapping an expanded rect (for large maps)."""
    ts = tile_map.tile_size
    r = rect.inflate(pad + ts, pad + ts)
    min_c = max(0, r.left // ts)
    min_r = max(0, r.top // ts)
    max_c = min(tile_map.cols - 1, (r.right - 1) // ts)
    max_r = min(tile_map.rows - 1, (r.bottom - 1) // ts)
    out: list[pygame.Rect] = []
    for row in range(min_r, max_r + 1):
        for col in range(min_c, max_c + 1):
            if tile_map.walls[row][col] != WALL_NONE:
                out.append(pygame.Rect(col * ts, row * ts, ts, ts))
    for o in tile_map.objects:
        if o.blocks and r.colliderect(o.rect):
            out.append(o.rect)
    return out


def move_and_slide_world(
    rect: pygame.Rect,
    velocity: pygame.math.Vector2,
    tile_map: TileMap,
) -> None:
    """
    Tile + blocking-object collision without building a global wall rect list.
    Suitable for very large TileMaps.
    """
    if velocity.x != 0:
        rect.x += int(round(velocity.x))
        for _ in range(6):
            solids = _collect_solid_rects_near(rect, tile_map)
            hit = None
            for w in solids:
                if rect.colliderect(w):
                    hit = w
                    break
            if hit is None:
                break
            if velocity.x > 0:
                rect.right = hit.left
            else:
                rect.left = hit.right

    if velocity.y != 0:
        rect.y += int(round(velocity.y))
        for _ in range(6):
            solids = _collect_solid_rects_near(rect, tile_map)
            hit = None
            for w in solids:
                if rect.colliderect(w):
                    hit = w
                    break
            if hit is None:
                break
            if velocity.y > 0:
                rect.bottom = hit.top
            else:
                rect.top = hit.bottom


def move_and_slide(
    rect: pygame.Rect,
    velocity: pygame.math.Vector2,
    wall_rects: Iterable[pygame.Rect],
) -> None:
    """
    Move rect by velocity, resolving wall collisions on X then Y (sliding along walls).
    """
    if velocity.x != 0:
        rect.x += int(round(velocity.x))
        for w in wall_rects:
            if rect.colliderect(w):
                if velocity.x > 0:
                    rect.right = w.left
                else:
                    rect.left = w.right

    if velocity.y != 0:
        rect.y += int(round(velocity.y))
        for w in wall_rects:
            if rect.colliderect(w):
                if velocity.y > 0:
                    rect.bottom = w.top
                else:
                    rect.top = w.bottom


def point_in_rect(px: float, py: float, r: pygame.Rect) -> bool:
    return r.collidepoint(px, py)


def clamp_rect_to_bounds(
    rect: pygame.Rect,
    min_x: int,
    min_y: int,
    max_x: int,
    max_y: int,
) -> None:
    """Keep rect inside [min_x, min_y] .. [max_x, max_y] (max are exclusive edges)."""
    rect.clamp_ip(pygame.Rect(min_x, min_y, max_x - min_x, max_y - min_y))
