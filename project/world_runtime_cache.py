"""
Cached procedural world per save seed — avoids regenerating the full map on every
Chamber ↔ surface transition (major source of hitch).
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple

import pygame

from loot_system import LootPickup, build_zones_from_world, spawn_initial_loot
from world_gen import generate_survival_world

if TYPE_CHECKING:
    from sprite_atlas import SpriteAtlas


@dataclass
class WorldRuntimeData:
    seed: int
    tile_map: object
    chamber_center: Tuple[float, float]
    entrance_trigger: pygame.Rect
    loot_interiors: List[Tuple[int, int]]
    car_centers: List[Tuple[int, int]]
    reachable_mask: List[List[bool]]
    loot_zones: list
    wall_rects_cache: List[pygame.Rect]
    object_block_rects: List[pygame.Rect]
    loot_template: List[LootPickup]


_CACHE: Dict[int, WorldRuntimeData] = {}


def invalidate_world_cache(seed: Optional[int] = None) -> None:
    if seed is None:
        _CACHE.clear()
    else:
        _CACHE.pop(int(seed), None)


def clone_loot_template(template: List[LootPickup]) -> List[LootPickup]:
    return [
        LootPickup(
            pygame.Rect(p.rect),
            p.item_id,
            p.amount,
            p.zone_kind,
            p.anchor_xy,
            True,
        )
        for p in template
    ]


def get_world_runtime(
    atlas: "SpriteAtlas",
    seed: int,
    workbench_tier_bonus: int = 0,
) -> WorldRuntimeData:
    seed = int(seed) or 1
    hit = _CACHE.get(seed)
    if hit is not None:
        return hit

    (
        tile_map,
        chamber_center,
        entrance_trigger,
        loot_interiors,
        car_centers,
        reachable_mask,
    ) = generate_survival_world(atlas, seed=seed)

    pw, ph = tile_map.pixel_width, tile_map.pixel_height
    wall_rects_cache = list(tile_map.get_wall_rects())
    object_block_rects = [o.rect for o in tile_map.objects if o.blocks]

    loot_rng = random.Random(seed + 901)
    loot_zones = build_zones_from_world(
        loot_rng,
        pw,
        ph,
        chamber_center,
        car_positions=car_centers,
        building_interiors=loot_interiors,
    )
    loot_n = int(78 + (pw * ph) / 260_000)
    loot_template = spawn_initial_loot(
        loot_rng,
        pw,
        ph,
        chamber_center,
        loot_zones,
        count=loot_n,
        wall_rects_hint=wall_rects_cache,
        reachable_mask=reachable_mask,
        tile_size=tile_map.tile_size,
        object_block_rects=object_block_rects,
        workbench_tier_bonus=workbench_tier_bonus,
    )

    data = WorldRuntimeData(
        seed=seed,
        tile_map=tile_map,
        chamber_center=chamber_center,
        entrance_trigger=entrance_trigger,
        loot_interiors=loot_interiors,
        car_centers=car_centers,
        reachable_mask=reachable_mask,
        loot_zones=loot_zones,
        wall_rects_cache=wall_rects_cache,
        object_block_rects=object_block_rects,
        loot_template=loot_template,
    )
    _CACHE[seed] = data
    return data
