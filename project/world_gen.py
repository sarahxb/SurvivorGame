"""
Procedural open-world style map: roads, ruins, props, collision-aware placement.
Chamber door is carved into the south map border (highway-aligned); props are kept clear of that band.

Post-generation guarantees:
- The whole road network (primary + secondary) is re-carved after ruins so
  buildings can never fully wall off arterial routes.
- Every building interior (loot zone) is BFS-connected to the chamber
  entrance. If a ruin ended up sealed, an extra doorway is drilled toward
  the nearest reachable road cell.
- The function returns a per-tile reachability mask used by the loot
  spawner to keep pickups from landing in unreachable pockets.
"""

from __future__ import annotations

import collections
import random
from typing import TYPE_CHECKING, List, Optional, Tuple

import pygame

from map import (
    FLOOR_CONCRETE,
    FLOOR_CRACKED,
    FLOOR_GRASS,
    MapObject,
    TileMap,
    WALL_BRICK,
    WALL_CONCRETE,
    WALL_NONE,
    WALL_RUIN,
)

if TYPE_CHECKING:
    from sprite_atlas import SpriteAtlas


def _compute_reachable_mask(
    walls: List[List[int]],
    start_cell: Tuple[int, int],
) -> List[List[bool]]:
    """BFS over WALL_NONE tiles from ``start_cell``."""
    rows = len(walls)
    cols = len(walls[0]) if rows else 0
    mask = [[False] * cols for _ in range(rows)]
    sc, sr = start_cell
    if not (0 <= sr < rows and 0 <= sc < cols):
        return mask
    if walls[sr][sc] != WALL_NONE:
        return mask
    queue = collections.deque([(sc, sr)])
    mask[sr][sc] = True
    while queue:
        c, r = queue.popleft()
        for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nc, nr = c + dc, r + dr
            if 0 <= nc < cols and 0 <= nr < rows and not mask[nr][nc] and walls[nr][nc] == WALL_NONE:
                mask[nr][nc] = True
                queue.append((nc, nr))
    return mask


def generate_survival_world(
    atlas: Optional["SpriteAtlas"],
    seed: int,
    cols: int = 260,
    rows: int = 175,
    tile_size: int = 32,
) -> Tuple[
    TileMap,
    Tuple[float, float],
    pygame.Rect,
    List[Tuple[int, int]],
    List[Tuple[int, int]],
    List[List[bool]],
]:
    """
    Returns (tile_map, chamber_entrance_world_center_xy, entrance_trigger_rect_world,
    loot_interior_centers_world_xy, abandoned_car_centers_world_xy,
    reachable_mask[row][col]).
    Chamber interior is not part of this map — only the surface door on the south wall.
    """
    rng = random.Random(seed)
    mid_c, mid_r = cols // 2, rows // 2

    floor: List[List[int]] = []
    walls: List[List[int]] = []
    for r in range(rows):
        fr: List[int] = []
        wr: List[int] = []
        for c in range(cols):
            if r == 0 or r == rows - 1 or c == 0 or c == cols - 1:
                fr.append(FLOOR_CONCRETE)
                wr.append(WALL_BRICK if (c + r) % 2 else WALL_CONCRETE)
            else:
                t = rng.random()
                if t < 0.52:
                    fr.append(FLOOR_GRASS)
                elif t < 0.82:
                    fr.append(FLOOR_CONCRETE)
                else:
                    fr.append(FLOOR_CRACKED)
                wr.append(WALL_NONE)
        floor.append(fr)
        walls.append(wr)

    def is_road_cell(c: int, r: int) -> bool:
        if c < 0 or r < 0 or c >= cols or r >= rows:
            return False
        # 3-tile wide horizontal + vertical highways through center
        if abs(r - mid_r) <= 1:
            return True
        if abs(c - mid_c) <= 1:
            return True
        return False

    def carve_roads() -> None:
        for r in range(rows):
            for c in range(cols):
                if is_road_cell(c, r) and walls[r][c] != WALL_NONE:
                    walls[r][c] = WALL_NONE
                    floor[r][c] = FLOOR_CONCRETE

    carve_roads()

    def carve_secondary_grid(step: int = 46, half_w: int = 1) -> None:
        """Extra navigable corridors so the map cannot dead-end away from the main cross."""
        for c in range(step, cols - 1, step):
            if abs(c - mid_c) <= 4:
                continue
            for r in range(1, rows - 1):
                for dc in range(-half_w, half_w + 1):
                    cc = c + dc
                    if 1 <= cc < cols - 1:
                        walls[r][cc] = WALL_NONE
                        floor[r][cc] = FLOOR_CONCRETE
        for r in range(step, rows - 1, step):
            if abs(r - mid_r) <= 4:
                continue
            for c in range(1, cols - 1):
                for dr in range(-half_w, half_w + 1):
                    rr = r + dr
                    if 1 <= rr < rows - 1:
                        walls[rr][c] = WALL_NONE
                        floor[rr][c] = FLOOR_CONCRETE

    carve_secondary_grid()

    loot_interior_centers: List[Tuple[int, int]] = []
    # Track each ruin so we can guarantee an opening to the road network
    # after every ruin has been placed.
    interior_cells: List[Tuple[int, int, int, int]] = []  # (c0, r0, w, h)
    ts = tile_size

    def place_ruin_box(c0: int, r0: int, w: int, h: int, variant: int) -> None:
        """Hollow rectangle with single opening toward nearest road."""
        for r in range(r0, r0 + h):
            for c in range(c0, c0 + w):
                if r < 1 or c < 1 or r >= rows - 1 or c >= cols - 1:
                    continue
                if is_road_cell(c, r):
                    continue
                on_edge = r == r0 or r == r0 + h - 1 or c == c0 or c == c0 + w - 1
                if on_edge:
                    walls[r][c] = variant
                    floor[r][c] = FLOOR_CRACKED
                else:
                    walls[r][c] = WALL_NONE
                    floor[r][c] = FLOOR_CRACKED
        # doorway: pick edge cell closest to road and clear it
        candidates: List[Tuple[int, int]] = []
        for c in range(c0, c0 + w):
            candidates.append((c, r0))
            candidates.append((c, r0 + h - 1))
        for r in range(r0, r0 + h):
            candidates.append((c0, r))
            candidates.append((c0 + w - 1, r))

        def road_dist(cc: int, rr: int) -> float:
            return min(abs(rr - mid_r), abs(cc - mid_c))

        candidates.sort(key=lambda p: road_dist(p[0], p[1]))
        for cc, rr in candidates[:4]:
            if 1 <= rr < rows - 1 and 1 <= cc < cols - 1:
                walls[rr][cc] = WALL_NONE
                floor[rr][cc] = FLOOR_CRACKED
                break
        if w >= 5 and h >= 5:
            icx = (c0 + w // 2) * ts + ts // 2
            icy = (r0 + h // 2) * ts + ts // 2
            loot_interior_centers.append((icx, icy))
            interior_cells.append((c0, r0, w, h))

    # Scatter hollow ruins away from the central intersection
    ruin_budget = max(140, (cols * rows) // 120)
    for _ in range(ruin_budget):
        bw = rng.randint(5, 11)
        bh = rng.randint(5, 11)
        cx = rng.randint(8, cols - bw - 8)
        cy = rng.randint(8, rows - bh - 8)
        if abs(cx - mid_c) < 10 and abs(cy - mid_r) < 10:
            continue
        if is_road_cell(cx, cy) or is_road_cell(cx + bw, cy + bh):
            continue
        place_ruin_box(cx, cy, bw, bh, WALL_RUIN if rng.random() < 0.55 else WALL_BRICK)

    # Re-open secondary arteries after ruins (prevents accidental full seals).
    carve_secondary_grid()

    objs: List[MapObject] = []
    car_centers: List[Tuple[int, int]] = []
    south_door_c = cols // 2

    def add_object(x: int, y: int, key: str, blocks: bool) -> None:
        w, h = ts, ts // 2 if key == "debris" else ts
        if key == "car":
            w, h = int(ts * 1.85), ts
        elif key == "barrier":
            w, h = ts * 2, ts // 2
        if atlas and key in atlas.objects:
            surf = atlas.objects[key]
            w, h = surf.get_width(), surf.get_height()
        rect = pygame.Rect(x, y, w, h)
        if y >= (rows - 5) * ts and abs(int(x // ts) - south_door_c) <= 4:
            return
        # never place blocking props on road cells (AABB sample corners)
        corners = [
            (rect.left, rect.top),
            (rect.right - 1, rect.top),
            (rect.left, rect.bottom - 1),
            (rect.right - 1, rect.bottom - 1),
        ]
        if any(is_road_cell(int(px // ts), int(py // ts)) for px, py in corners):
            return
        objs.append(MapObject(rect, key, blocks=blocks))
        if key == "car":
            car_centers.append((rect.centerx, rect.centery))

    prop_budget = max(300, (cols * rows) // 180)
    for _ in range(prop_budget):
        key = rng.choice(["crate", "barrier", "debris", "car", "crate", "debris"])
        x = rng.randint(2, cols * ts - ts * 3)
        y = rng.randint(2, rows * ts - ts * 3)
        add_object(x, y, key, blocks=key != "debris")

    # Chamber entrance: gap in the SOUTH perimeter wall (bunker door) + walkable row in front.
    door_c = south_door_c
    for dc in range(-2, 3):
        c = door_c + dc
        if 1 <= c < cols - 1:
            walls[rows - 1][c] = WALL_NONE
            floor[rows - 1][c] = FLOOR_CONCRETE
            walls[rows - 2][c] = WALL_NONE
            floor[rows - 2][c] = FLOOR_CONCRETE

    door_w = ts * 5
    door_h = ts * 2
    ex = (door_c - 2) * ts
    ey = (rows - 2) * ts
    objs.append(MapObject(pygame.Rect(ex, ey, door_w, door_h), "chamber_door", blocks=False))

    # --- Reachability post-pass --------------------------------------------
    # Start BFS from the chamber door cell on the surface (just north of the
    # south perimeter wall, in the doorway gap).
    start_c = door_c
    start_r = rows - 2  # walkable row immediately inside the door gap

    # Re-carve the secondary road grid once more so prop placement above
    # cannot have visually "filled" any artery near a ruin boundary.
    carve_secondary_grid()

    # Drill an emergency opening into any sealed-off ruin: pick the side
    # nearest to a reachable WALL_NONE cell and break a single wall tile.
    def open_path_to_road(c0: int, r0: int, w: int, h: int) -> None:
        # Sample interior center; if already reachable, nothing to do.
        mask = _compute_reachable_mask(walls, (start_c, start_r))
        icx = c0 + w // 2
        icy = r0 + h // 2
        if 0 <= icx < cols and 0 <= icy < rows and mask[icy][icx]:
            return
        # Walk outward from each edge cell, looking for the closest reachable
        # cell within 6 tiles; carve the path through wall tiles in between.
        edge_cells: List[Tuple[int, int, int, int]] = []  # (c, r, dc, dr)
        for c in range(c0, c0 + w):
            edge_cells.append((c, r0, 0, -1))
            edge_cells.append((c, r0 + h - 1, 0, 1))
        for r in range(r0, r0 + h):
            edge_cells.append((c0, r, -1, 0))
            edge_cells.append((c0 + w - 1, r, 1, 0))
        for c, r, dc, dr in edge_cells:
            cc, rr = c + dc, r + dr
            for _step in range(6):
                if not (1 <= cc < cols - 1 and 1 <= rr < rows - 1):
                    break
                if walls[rr][cc] == WALL_NONE and mask[rr][cc]:
                    # Carve straight back from here to the ruin edge.
                    pc, pr = c, r
                    walls[pr][pc] = WALL_NONE
                    floor[pr][pc] = FLOOR_CRACKED
                    sc, sr = c, r
                    while (sc, sr) != (cc, rr):
                        sc += dc
                        sr += dr
                        if 1 <= sc < cols - 1 and 1 <= sr < rows - 1:
                            walls[sr][sc] = WALL_NONE
                            floor[sr][sc] = FLOOR_CRACKED
                    return
                cc += dc
                rr += dr

    for (c0, r0, w, h) in interior_cells:
        open_path_to_road(c0, r0, w, h)

    reachable_mask = _compute_reachable_mask(walls, (start_c, start_r))

    tile_map = TileMap(floor, walls, tile_size=tile_size, atlas=atlas, objects=objs)
    entrance_center = (ex + door_w * 0.5, ey + door_h * 0.5)
    trigger = pygame.Rect(ex - 10, ey - 24, door_w + 20, door_h + 36)
    return (
        tile_map,
        entrance_center,
        trigger,
        loot_interior_centers,
        car_centers,
        reachable_mask,
    )
