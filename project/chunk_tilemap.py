"""
Chunk-baked tile layers: chunks are built on demand and evicted when far from the camera
so large worlds do not pre-bake thousands of surfaces at load time.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Dict, List, Tuple

import pygame

from map import WALL_NONE

if TYPE_CHECKING:
    from map import TileMap
    from sprite_atlas import SpriteAtlas


CHUNK_TILES = 24  # tiles per chunk edge
_MAX_CACHED_CHUNKS = 180


class TileChunkCache:
    """Bakes floor+wall into chunk surfaces; culled to camera frustum; lazy + LRU-ish eviction."""

    def __init__(self, tile_map: "TileMap", atlas: "SpriteAtlas") -> None:
        self.tile_map = tile_map
        self.atlas = atlas
        self.ts = tile_map.tile_size
        self.chunks: Dict[Tuple[int, int], pygame.Surface] = {}

    def _variant(self, r: int, c: int, base: int) -> int:
        return (base + ((r // 2) ^ (c // 2)) + (r + c)) % 3

    def _bake_chunk(self, cx: int, cy: int) -> pygame.Surface:
        tm = self.tile_map
        ts = self.ts
        cw = min(CHUNK_TILES, tm.cols - cx * CHUNK_TILES)
        ch = min(CHUNK_TILES, tm.rows - cy * CHUNK_TILES)
        wpx, hpx = cw * ts, ch * ts
        surf = pygame.Surface((wpx, hpx))
        surf.fill((46, 50, 58))
        for ly in range(ch):
            for lx in range(cw):
                c = cx * CHUNK_TILES + lx
                r = cy * CHUNK_TILES + ly
                fid = self._variant(r, c, tm.floor[r][c] % 3)
                wid = tm.walls[r][c]
                dx, dy = lx * ts, ly * ts
                if self.atlas:
                    surf.blit(self.atlas.floor_tiles[fid], (dx, dy))
                    if wid != WALL_NONE:
                        wi = (wid - 1) % len(self.atlas.wall_tiles)
                        surf.blit(self.atlas.wall_tiles[wi], (dx, dy))
                else:
                    pygame.draw.rect(surf, (50, 56, 66), (dx, dy, ts, ts))
        return surf.convert()

    def _ensure_chunk(self, cx: int, cy: int) -> pygame.Surface:
        key = (cx, cy)
        if key not in self.chunks:
            self.chunks[key] = self._bake_chunk(cx, cy)
        return self.chunks[key]

    def _evict_distant(self, focus_cx: int, focus_cy: int) -> None:
        if len(self.chunks) <= _MAX_CACHED_CHUNKS:
            return
        keys: List[Tuple[int, int]] = list(self.chunks.keys())
        keys.sort(key=lambda k: (k[0] - focus_cx) ** 2 + (k[1] - focus_cy) ** 2, reverse=True)
        for k in keys:
            if len(self.chunks) <= _MAX_CACHED_CHUNKS:
                break
            if k == (focus_cx, focus_cy):
                continue
            del self.chunks[k]

    def draw(self, surface: pygame.Surface, camera) -> None:
        tm = self.tile_map
        ts = self.ts
        zoom = getattr(camera, "zoom", 1.0) or 1.0
        margin = ts * 2
        wx0 = camera.x - margin / zoom
        wy0 = camera.y - margin / zoom
        wx1 = camera.x + camera.screen_width / zoom + margin / zoom
        wy1 = camera.y + camera.screen_height / zoom + margin / zoom

        ncol = (tm.cols + CHUNK_TILES - 1) // CHUNK_TILES
        nrow = (tm.rows + CHUNK_TILES - 1) // CHUNK_TILES
        chunk_px = CHUNK_TILES * ts
        c0 = max(0, int(wx0 // chunk_px))
        r0 = max(0, int(wy0 // chunk_px))
        c1 = min(ncol - 1, int(wx1 // chunk_px))
        r1 = min(nrow - 1, int(wy1 // chunk_px))
        c0 = max(0, c0 - 1)
        r0 = max(0, r0 - 1)
        c1 = min(ncol - 1, c1 + 1)
        r1 = min(nrow - 1, r1 + 1)
        if c1 < c0:
            c0, c1 = 0, ncol - 1
        if r1 < r0:
            r0, r1 = 0, nrow - 1

        pcx = int((camera.x + camera.screen_width / (2 * zoom)) // chunk_px)
        pcy = int((camera.y + camera.screen_height / (2 * zoom)) // chunk_px)

        for cy in range(r0, r1 + 1):
            for cx in range(c0, c1 + 1):
                chunk = self._ensure_chunk(cx, cy)
                wx = cx * CHUNK_TILES * ts
                wy = cy * CHUNK_TILES * ts
                sx, sy = camera.world_to_screen(wx, wy)
                sw = int(chunk.get_width() * zoom)
                sh = int(chunk.get_height() * zoom)
                if zoom != 1.0:
                    scaled = pygame.transform.scale(chunk, (max(1, sw), max(1, sh)))
                    surface.blit(scaled, (int(sx), int(sy)))
                else:
                    surface.blit(chunk, (int(sx), int(sy)))
        self._evict_distant(pcx, pcy)
