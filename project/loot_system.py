"""
World loot system.

Design goals:
- Realistic scarcity early on: very few bullets / no weapons near the Chamber.
- Distance-based progression: further from Chamber => more loot, better tier
  (basic / military / rare).
- Diverse spawn zones: abandoned cars, ruined buildings ("stores"), military
  sites, hospitals, police stations, abandoned labs, and hidden stashes — each
  biases loot categories differently. Rare tech and best rolls skew with
  distance from the Chamber.
- Sprite-based pickups (no colored rectangles).
- Respawn: collected pickups schedule a randomised respawn (10 min .. a few
  hours) at a nearby position within the same zone.

Public API used by world_scene / save_system:
- spawn_initial_loot(rng, world_w, world_h, chamber_xy, *, zones, count, ...)
- LootPickup(rect, item_id, amount, zone_kind, anchor_xy)
- LootPickup.draw(surface, camera, atlas) - sprite-based
- LootRespawnQueue + helpers for save serialisation
- ZoneAnchor / build_zones_from_world() - groups spawn anchors by kind
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple

import pygame

from inventory import ItemId
from loot_sprites import loot_glow_color, loot_glow_surface
from weapons import (
    LOOT_ITEM_TO_WEAPON_ID,
    TIER_BASIC,
    TIER_MILITARY,
    TIER_RARE,
    WEAPON_ID_TO_AMMO_ITEM,
    WEAPON_ID_TO_TIER,
)


# -----------------------------------------------------------------------------
# Tier model
# -----------------------------------------------------------------------------


def tier_from_distance(dist: float, max_dist: float = 6400.0) -> int:
    """Discretise distance from chamber into BASIC / MILITARY / RARE.

    Slightly stretched curve so mid-map already feels richer than the
    doorstep ring, and deep runs skew RARE more often (temptation to push out).
    """
    t = max(0.0, min(1.0, dist / max_dist))
    if t < 0.18:
        return TIER_BASIC
    if t < 0.55:
        return TIER_MILITARY
    return TIER_RARE


def _tier_order_index(tier: int) -> int:
    order = (TIER_BASIC, TIER_MILITARY, TIER_RARE)
    try:
        return order.index(tier)
    except ValueError:
        return 0


def bump_tier_with_workbench(tier: int, dist: float, bonus_steps: int) -> int:
    """
    Chamber workbench: slightly better tier rolls once you are away from the door.
    Never upgrades BASIC loot within the immediate doorstep ring.
    """
    if bonus_steps <= 0:
        return tier
    if dist < 780:
        return tier
    order = (TIER_BASIC, TIER_MILITARY, TIER_RARE)
    i = _tier_order_index(tier)
    # Farther out, more of the configured bonus applies.
    depth = min(1.0, max(0.0, (dist - 780.0) / 3400.0))
    steps = int(round(bonus_steps * (0.35 + 0.65 * depth)))
    steps = max(0, min(bonus_steps, steps))
    return order[min(len(order) - 1, i + steps)]


def _tier_progression_bias(dist: float, max_dist: float = 6400.0) -> float:
    """Continuous 0..1 weight used to bias quantities upward with distance."""
    return max(0.0, min(1.0, (dist - 220.0) / max_dist))


# -----------------------------------------------------------------------------
# Zone anchors (where the world *could* place loot)
# -----------------------------------------------------------------------------


# Zone kinds — drive the loot table and the visual "where it makes sense"
ZONE_ROADSIDE = "roadside"     # generic outdoor edges (BASIC bias)
ZONE_CAR = "car"               # abandoned vehicles
ZONE_STORE = "store"           # ruined building interior (food/water/ammo)
ZONE_MILITARY = "military"     # rare crate cluster (MILITARY+)
ZONE_HIDDEN = "hidden"         # off-the-beaten-path stash (RARE leaning)
ZONE_HOSPITAL = "hospital"     # medical + survival supplies
ZONE_POLICE = "police"         # ammo + weapon parts + batteries
ZONE_LAB = "lab"               # tech + scrap + rare ammo (tier_boost on anchor)


@dataclass
class ZoneAnchor:
    """One spawn focus for loot. Multiple pickups can spawn around it."""

    x: int
    y: int
    kind: str
    radius: int = 60   # how far around the anchor pickups may scatter
    tier_boost: int = 0  # virtual +N tier steps for rolls (labs / hard POIs)


def tier_boost_for_zone_kind(kind: str) -> int:
    """Persisted respawns only store zone_kind; recover tier boost for special POIs."""
    if kind == ZONE_LAB:
        return 1
    return 0


@dataclass
class LootPickup:
    rect: pygame.Rect
    item_id: str
    amount: int
    zone_kind: str = ZONE_ROADSIDE
    anchor_xy: Tuple[int, int] = (0, 0)
    alive: bool = True

    def draw(self, surface: pygame.Surface, camera, atlas=None) -> None:
        if not self.alive:
            return
        sx, sy = camera.world_to_screen(self.rect.x, self.rect.y)
        sw, sh = surface.get_size()
        if sx < -96 or sy < -96 or sx > sw + 96 or sy > sh + 96:
            return

        spr = atlas.loot_sprite(self.item_id) if atlas else None
        cx = sx + self.rect.width // 2
        cy = sy + self.rect.height // 2

        # Soft halo behind the sprite so items pop against the ground tiles.
        # Slightly larger for weapons (they're chunkier already, but the halo
        # signals "important"). Uses additive blending for legibility on
        # both light and dark floors.
        if spr is not None:
            glow_d = max(spr.get_width(), spr.get_height()) + 14
        else:
            glow_d = self.rect.width + 18
        glow = loot_glow_surface(glow_d, self.item_id)
        surface.blit(
            glow,
            (cx - glow.get_width() // 2, cy - glow.get_height() // 2),
            special_flags=pygame.BLEND_RGBA_ADD,
        )

        if spr is not None:
            ox = cx - spr.get_width() // 2
            oy = cy - spr.get_height() // 2
            surface.blit(spr, (ox, oy))
            # Thin outline ring so the item silhouette is crisp even on busy floor.
            ring_color = loot_glow_color(self.item_id)
            pygame.draw.circle(
                surface,
                (ring_color[0], ring_color[1], ring_color[2], 200),
                (cx, cy),
                max(spr.get_width(), spr.get_height()) // 2 + 2,
                1,
            )
            return

        # Defensive fallback (should not trigger since atlas always builds these).
        pygame.draw.circle(surface, (200, 200, 200), (cx, cy), max(4, self.rect.width // 3))


# -----------------------------------------------------------------------------
# Loot tables per (zone_kind, tier)
# -----------------------------------------------------------------------------


# Each entry is (item_id, weight, base_min, base_max). The amount actually
# rolled is base_min..base_max plus a small dist-scaled bonus.
LootEntry = Tuple[str, float, int, int]


def _table_basic(zone_kind: str) -> List[LootEntry]:
    food = (ItemId.FOOD.value, 1.0, 1, 3)
    water = (ItemId.WATER.value, 1.0, 1, 3)
    medkit_low = (ItemId.MEDKIT.value, 0.22, 1, 1)
    pistol_ammo_scarce = (ItemId.AMMO_PISTOL.value, 0.78, 6, 14)
    scrap = (ItemId.SCRAP.value, 0.35, 1, 4)
    parts = (ItemId.WEAPON_PARTS.value, 0.2, 1, 2)
    battery = (ItemId.BATTERY.value, 0.15, 1, 1)

    if zone_kind == ZONE_HOSPITAL:
        return [food, food, water, water, medkit_low, medkit_low, pistol_ammo_scarce, scrap]
    if zone_kind == ZONE_POLICE:
        return [pistol_ammo_scarce, parts, battery, food, water, medkit_low]
    if zone_kind == ZONE_LAB:
        return [scrap, battery, pistol_ammo_scarce, water]
    if zone_kind == ZONE_STORE:
        return [food, food, water, water, pistol_ammo_scarce, medkit_low, scrap]
    if zone_kind == ZONE_CAR:
        return [pistol_ammo_scarce, food, water, medkit_low, battery]
    if zone_kind == ZONE_HIDDEN:
        return [pistol_ammo_scarce, medkit_low, food, water, scrap]
    return [food, water, pistol_ammo_scarce, medkit_low]


def _table_military(zone_kind: str) -> List[LootEntry]:
    food = (ItemId.FOOD.value, 0.7, 1, 3)
    water = (ItemId.WATER.value, 0.7, 1, 3)
    medkit = (ItemId.MEDKIT.value, 0.5, 1, 2)
    pistol_ammo = (ItemId.AMMO_PISTOL.value, 0.75, 8, 20)
    shotgun_ammo = (ItemId.AMMO_SHOTGUN.value, 0.65, 5, 12)
    smg_ammo = (ItemId.AMMO_SMG.value, 0.6, 18, 38)
    parts = (ItemId.WEAPON_PARTS.value, 0.55, 2, 6)
    scrap = (ItemId.SCRAP.value, 0.45, 3, 10)
    battery = (ItemId.BATTERY.value, 0.35, 1, 3)
    weapon_shotgun = (ItemId.WEAPON_SHOTGUN.value, 0.14, 1, 1)
    weapon_smg = (ItemId.WEAPON_SMG.value, 0.12, 1, 1)

    if zone_kind == ZONE_MILITARY:
        return [
            shotgun_ammo,
            smg_ammo,
            pistol_ammo,
            parts,
            scrap,
            battery,
            weapon_shotgun,
            weapon_smg,
            medkit,
            food,
            water,
        ]
    if zone_kind == ZONE_HOSPITAL:
        return [medkit, medkit, food, water, pistol_ammo, scrap, shotgun_ammo]
    if zone_kind == ZONE_POLICE:
        return [pistol_ammo, shotgun_ammo, smg_ammo, parts, parts, battery, medkit]
    if zone_kind == ZONE_LAB:
        return [smg_ammo, pistol_ammo, scrap, scrap, battery, parts, medkit]
    if zone_kind == ZONE_STORE:
        return [food, water, food, pistol_ammo, shotgun_ammo, medkit, scrap]
    if zone_kind == ZONE_CAR:
        return [pistol_ammo, shotgun_ammo, smg_ammo, medkit, food, water, battery]
    if zone_kind == ZONE_HIDDEN:
        return [shotgun_ammo, smg_ammo, weapon_shotgun, medkit, pistol_ammo, parts]
    return [food, water, pistol_ammo, shotgun_ammo, medkit, parts]


def _table_rare(zone_kind: str) -> List[LootEntry]:
    food = (ItemId.FOOD.value, 0.45, 2, 5)
    water = (ItemId.WATER.value, 0.45, 2, 5)
    medkit = (ItemId.MEDKIT.value, 0.6, 1, 3)
    rifle_ammo = (ItemId.AMMO_RIFLE.value, 0.72, 16, 36)
    sniper_ammo = (ItemId.AMMO_SNIPER.value, 0.42, 5, 12)
    smg_ammo = (ItemId.AMMO_SMG.value, 0.58, 32, 70)
    shotgun_ammo = (ItemId.AMMO_SHOTGUN.value, 0.52, 8, 18)
    pistol_ammo = (ItemId.AMMO_PISTOL.value, 0.5, 14, 28)
    parts = (ItemId.WEAPON_PARTS.value, 0.62, 3, 10)
    scrap = (ItemId.SCRAP.value, 0.58, 6, 18)
    battery = (ItemId.BATTERY.value, 0.42, 2, 5)
    tech = (ItemId.TECH_MODULE.value, 0.22, 1, 2)
    weapon_rifle = (ItemId.WEAPON_RIFLE.value, 0.18, 1, 1)
    weapon_sniper = (ItemId.WEAPON_SNIPER.value, 0.1, 1, 1)
    weapon_smg = (ItemId.WEAPON_SMG.value, 0.12, 1, 1)

    if zone_kind == ZONE_MILITARY:
        return [
            rifle_ammo,
            smg_ammo,
            sniper_ammo,
            weapon_rifle,
            weapon_sniper,
            weapon_smg,
            parts,
            tech,
            medkit,
            scrap,
            battery,
        ]
    if zone_kind == ZONE_LAB:
        return [
            tech,
            tech,
            rifle_ammo,
            sniper_ammo,
            scrap,
            battery,
            parts,
            smg_ammo,
            medkit,
        ]
    if zone_kind == ZONE_HOSPITAL:
        return [medkit, medkit, rifle_ammo, smg_ammo, food, water, scrap, battery]
    if zone_kind == ZONE_POLICE:
        return [shotgun_ammo, smg_ammo, rifle_ammo, parts, parts, battery, weapon_smg, pistol_ammo]
    if zone_kind == ZONE_HIDDEN:
        return [rifle_ammo, sniper_ammo, weapon_rifle, weapon_sniper, medkit, tech, parts]
    if zone_kind == ZONE_STORE:
        return [food, water, medkit, rifle_ammo, smg_ammo, shotgun_ammo, scrap, tech]
    if zone_kind == ZONE_CAR:
        return [rifle_ammo, smg_ammo, shotgun_ammo, medkit, sniper_ammo, parts, battery]
    return [rifle_ammo, smg_ammo, medkit, food, water, tech]


def _table_for(tier: int, zone_kind: str) -> List[LootEntry]:
    if tier == TIER_BASIC:
        return _table_basic(zone_kind)
    if tier == TIER_MILITARY:
        return _table_military(zone_kind)
    return _table_rare(zone_kind)


def _weighted_pick(rng: random.Random, table: List[LootEntry]) -> LootEntry:
    total = sum(max(0.0001, e[1]) for e in table)
    pick = rng.random() * total
    acc = 0.0
    for e in table:
        acc += max(0.0001, e[1])
        if pick <= acc:
            return e
    return table[-1]


def roll_loot_item(
    rng: random.Random,
    tier: int,
    zone_kind: str,
    dist_bias: float,
    dist_px: float = 0.0,
) -> Tuple[str, int]:
    """Pick a (item_id, amount) using zone-aware tier table + light dist scaling."""
    table = _table_for(tier, zone_kind)
    item_id, _w, lo, hi = _weighted_pick(rng, table)

    # Rare tech should not roll meaningfully until deep + high tier (handled below).
    if item_id == ItemId.TECH_MODULE.value:
        if dist_px < 2100.0 or tier < TIER_RARE:
            if rng.random() < 0.92:
                return ItemId.SCRAP.value, rng.randint(4, 12)
            return ItemId.BATTERY.value, rng.randint(1, 4)

    # Weapons are always quantity 1.
    if item_id.startswith("weapon_"):
        return item_id, 1

    # Ammo scales noticeably with distance; food/water/medkit barely.
    if item_id.startswith("ammo_"):
        bonus = int(round(dist_bias * (hi - lo + 4)))
        return item_id, max(1, rng.randint(lo, hi) + bonus)

    if item_id in (ItemId.SCRAP.value, ItemId.WEAPON_PARTS.value):
        bonus = int(round(dist_bias * 4))
        return item_id, max(1, rng.randint(lo, hi) + bonus)
    if item_id in (ItemId.BATTERY.value, ItemId.TECH_MODULE.value):
        bonus = int(round(dist_bias * 2))
        return item_id, max(1, rng.randint(lo, hi) + bonus)

    bonus = int(round(dist_bias * 1.5))
    return item_id, max(1, rng.randint(lo, hi) + bonus)


# -----------------------------------------------------------------------------
# Spawning
# -----------------------------------------------------------------------------


def _rect_overlaps_any(rect: pygame.Rect, blockers: Optional[List[pygame.Rect]]) -> bool:
    if not blockers:
        return False
    return any(rect.colliderect(b) for b in blockers)


def _too_close_to_existing(x: int, y: int, others: List[LootPickup], min_d: int) -> bool:
    md = min_d * min_d
    for o in others:
        if (o.rect.x - x) ** 2 + (o.rect.y - y) ** 2 < md:
            return True
    return False


# Player footprint for loot clearance (slightly smaller than tile; see Player.HITBOX_*).
_PLAYER_CLEARANCE_W = 18
_PLAYER_CLEARANCE_H = 22


def _is_pixel_reachable(
    x: int,
    y: int,
    reachable_mask: Optional[List[List[bool]]],
    tile_size: int,
) -> bool:
    """The pixel coordinate must fall on a tile flagged reachable by the world BFS."""
    if reachable_mask is None:
        return True
    rows = len(reachable_mask)
    if rows == 0:
        return True
    cols = len(reachable_mask[0])
    c, r = x // tile_size, y // tile_size
    if 0 <= r < rows and 0 <= c < cols:
        return bool(reachable_mask[r][c])
    return False


def _has_clearance(
    cx: int,
    cy: int,
    wall_rects: Optional[List[pygame.Rect]],
    object_block_rects: Optional[List[pygame.Rect]],
) -> bool:
    """A player-sized footprint must fit at (cx, cy) without touching walls/props."""
    half_w = _PLAYER_CLEARANCE_W // 2 + 2
    half_h = _PLAYER_CLEARANCE_H // 2 + 2
    foot = pygame.Rect(cx - half_w, cy - half_h, half_w * 2, half_h * 2)
    if _rect_overlaps_any(foot, wall_rects):
        return False
    if _rect_overlaps_any(foot, object_block_rects):
        return False
    return True


def spawn_pickup_at_zone(
    rng: random.Random,
    anchor: ZoneAnchor,
    chamber_xy: Tuple[float, float],
    world_w: int,
    world_h: int,
    wall_rects_hint: Optional[List[pygame.Rect]] = None,
    existing: Optional[List[LootPickup]] = None,
    *,
    reachable_mask: Optional[List[List[bool]]] = None,
    tile_size: int = 32,
    object_block_rects: Optional[List[pygame.Rect]] = None,
    max_tries: int = 24,
    workbench_tier_bonus: int = 0,
) -> Optional[LootPickup]:
    """Place a pickup somewhere inside this anchor's radius, validated.

    Validation steps (all required to succeed):
      1. Inside world bounds.
      2. Not overlapping any wall rect (collision sample).
      3. Not overlapping any blocking object (crate / car / barrier).
      4. The underlying tile is reachable from the chamber entrance per the
         BFS mask, so it sits in a walkable pocket.
      5. A player-sized footprint can stand on it (4 px margin around the
         pickup rect to discourage spawning in a crack).
      6. Not stacked on top of another pickup.
    """
    cx, cy = chamber_xy
    for _ in range(max_tries):
        # Search closer to the anchor early, expand if needed.
        radius = anchor.radius
        ox = rng.randint(-radius, radius)
        oy = rng.randint(-radius, radius)
        x = max(40, min(world_w - 40, anchor.x + ox))
        y = max(40, min(world_h - 40, anchor.y + oy))
        rect = pygame.Rect(x, y, 22, 22)

        if _rect_overlaps_any(rect, wall_rects_hint):
            continue
        if _rect_overlaps_any(rect, object_block_rects):
            continue
        if not _is_pixel_reachable(rect.centerx, rect.centery, reachable_mask, tile_size):
            continue
        if not _has_clearance(rect.centerx, rect.centery, wall_rects_hint, object_block_rects):
            continue
        if existing and _too_close_to_existing(x, y, existing, min_d=28):
            continue

        dist = math.hypot(x - cx, y - cy)
        tier = tier_from_distance(dist)
        if dist < 600 and tier > TIER_BASIC:
            tier = TIER_BASIC
        tier = bump_tier_with_workbench(tier, dist, workbench_tier_bonus)
        if anchor.tier_boost:
            order_bt = (TIER_BASIC, TIER_MILITARY, TIER_RARE)
            ti = _tier_order_index(tier)
            tier = order_bt[min(len(order_bt) - 1, ti + anchor.tier_boost)]
        item_id, amt = roll_loot_item(
            rng, tier, anchor.kind, _tier_progression_bias(dist), dist_px=dist
        )
        if dist < 950 and item_id.startswith("weapon_"):
            item_id, amt = roll_loot_item(
                rng, TIER_BASIC, anchor.kind, 0.0, dist_px=dist
            )
        return LootPickup(
            rect=rect,
            item_id=item_id,
            amount=amt,
            zone_kind=anchor.kind,
            anchor_xy=(anchor.x, anchor.y),
        )
    return None


def _filter_reachable_zones(
    zones: List[ZoneAnchor],
    reachable_mask: Optional[List[List[bool]]],
    tile_size: int,
) -> List[ZoneAnchor]:
    """Drop anchors that sit inside an unreachable pocket entirely."""
    if reachable_mask is None:
        return zones
    rows = len(reachable_mask)
    cols = len(reachable_mask[0]) if rows else 0
    kept: List[ZoneAnchor] = []
    for z in zones:
        # Probe the anchor center and a small ring around it.
        ok = False
        for dx, dy in ((0, 0), (tile_size, 0), (-tile_size, 0), (0, tile_size), (0, -tile_size)):
            c = (z.x + dx) // tile_size
            r = (z.y + dy) // tile_size
            if 0 <= r < rows and 0 <= c < cols and reachable_mask[r][c]:
                ok = True
                break
        if ok:
            kept.append(z)
    return kept


def spawn_initial_loot(
    rng: random.Random,
    world_w: int,
    world_h: int,
    chamber_xy: Tuple[float, float],
    zones: List[ZoneAnchor],
    count: int,
    wall_rects_hint: Optional[List[pygame.Rect]] = None,
    *,
    reachable_mask: Optional[List[List[bool]]] = None,
    tile_size: int = 32,
    object_block_rects: Optional[List[pygame.Rect]] = None,
    workbench_tier_bonus: int = 0,
) -> List[LootPickup]:
    """Distribute pickups across the supplied zone anchors.

    Anchors closer to the chamber get fewer items (scarcity); zones further
    out and high-value POIs (military / lab / hospital / police / hidden) get
    more weight. Pickups never spawn
    inside walls, blocking objects, or unreachable pockets.
    """
    if not zones:
        return []

    zones = _filter_reachable_zones(zones, reachable_mask, tile_size)
    if not zones:
        return []

    cx, cy = chamber_xy
    zone_mul = {
        ZONE_LAB: 1.88,
        ZONE_MILITARY: 1.78,
        ZONE_HOSPITAL: 1.58,
        ZONE_POLICE: 1.52,
        ZONE_HIDDEN: 1.46,
        ZONE_STORE: 1.14,
        ZONE_CAR: 1.0,
        ZONE_ROADSIDE: 0.62,
    }
    weights: List[float] = []
    for z in zones:
        d = math.hypot(z.x - cx, z.y - cy)
        # Farther anchors pull more of the global loot budget (push outward).
        base = (0.26 + min(1.12, d / 3800.0)) * zone_mul.get(z.kind, 0.74)
        # Aggressively suppress spawns right next to chamber.
        if d < 700:
            base *= 0.17
        weights.append(base)

    out: List[LootPickup] = []
    guard = 0
    max_guard = count * 40 + 400
    while len(out) < count and guard < max_guard:
        guard += 1
        total = sum(weights)
        pick = rng.random() * total
        acc = 0.0
        chosen = zones[-1]
        for z, w in zip(zones, weights):
            acc += w
            if pick <= acc:
                chosen = z
                break
        pickup = spawn_pickup_at_zone(
            rng,
            chosen,
            chamber_xy,
            world_w,
            world_h,
            wall_rects_hint=wall_rects_hint,
            existing=out,
            reachable_mask=reachable_mask,
            tile_size=tile_size,
            object_block_rects=object_block_rects,
            workbench_tier_bonus=workbench_tier_bonus,
        )
        if pickup is not None:
            out.append(pickup)
    return out


# -----------------------------------------------------------------------------
# Zone construction
# -----------------------------------------------------------------------------


def _pick_zone_pos(
    rng: random.Random,
    cx: float,
    cy: float,
    world_w: int,
    world_h: int,
    min_d: float,
    max_d: Optional[float] = None,
    *,
    max_attempts: int = 72,
) -> Optional[Tuple[int, int]]:
    for _ in range(max_attempts):
        x = rng.randint(80, world_w - 80)
        y = rng.randint(80, world_h - 80)
        d = math.hypot(x - cx, y - cy)
        if d < min_d:
            continue
        if max_d is not None and d > max_d:
            continue
        return (int(x), int(y))
    return None


def build_zones_from_world(
    rng: random.Random,
    world_w: int,
    world_h: int,
    chamber_xy: Tuple[float, float],
    car_positions: Iterable[Tuple[int, int]],
    building_interiors: Iterable[Tuple[int, int]],
    *,
    military_count: int = 8,
    hospital_count: int = 5,
    police_count: int = 7,
    lab_count: int = 5,
    hidden_count: int = 16,
) -> List[ZoneAnchor]:
    """Combine map-generated landmarks into typed loot zones.

    - Ruined building interiors → STORE (general salvage).
    - Abandoned cars → CAR (compact mixed rolls).
    - MILITARY, HOSPITAL, POLICE, LAB → synthetic POIs at distance-appropriate
      rings (labs farthest + tier_boost). Each kind biases loot tables.
    - HIDDEN stashes → mid+ distance, rare-leaning tables.
    """
    cx, cy = chamber_xy
    zones: List[ZoneAnchor] = []

    for ix, iy in building_interiors:
        zones.append(ZoneAnchor(int(ix), int(iy), ZONE_STORE, radius=70))

    for (x, y) in car_positions:
        zones.append(ZoneAnchor(int(x), int(y), ZONE_CAR, radius=40))

    # Police: reachable tension sites — not on the doorstep, spread widely.
    placed = 0
    tries = 0
    while placed < police_count and tries < police_count * 36:
        tries += 1
        pos = _pick_zone_pos(
            rng, cx, cy, world_w, world_h, world_w * 0.09, max_attempts=48
        )
        if pos is None:
            continue
        zones.append(ZoneAnchor(pos[0], pos[1], ZONE_POLICE, radius=72))
        placed += 1

    # Hospitals: mid ring — strong meds / water, still a hike from safety.
    placed = 0
    tries = 0
    while placed < hospital_count and tries < hospital_count * 36:
        tries += 1
        pos = _pick_zone_pos(
            rng,
            cx,
            cy,
            world_w,
            world_h,
            world_w * 0.13,
            world_w * 0.52,
            max_attempts=48,
        )
        if pos is None:
            continue
        zones.append(ZoneAnchor(pos[0], pos[1], ZONE_HOSPITAL, radius=82))
        placed += 1

    # Military: far — weapons / ammo / high-tier bias.
    placed = 0
    tries = 0
    while placed < military_count and tries < military_count * 36:
        tries += 1
        pos = _pick_zone_pos(
            rng, cx, cy, world_w, world_h, world_w * 0.22, max_attempts=48
        )
        if pos is None:
            continue
        zones.append(ZoneAnchor(pos[0], pos[1], ZONE_MILITARY, radius=90))
        placed += 1

    # Abandoned labs: very far + virtual tier bump (tech / scrap / rare ammo).
    placed = 0
    tries = 0
    while placed < lab_count and tries < lab_count * 42:
        tries += 1
        pos = _pick_zone_pos(
            rng, cx, cy, world_w, world_h, world_w * 0.30, max_attempts=56
        )
        if pos is None:
            continue
        zones.append(
            ZoneAnchor(
                pos[0], pos[1], ZONE_LAB, radius=68, tier_boost=1
            )
        )
        placed += 1

    # Hidden caches: mid+ distance, never hugging the chamber.
    placed = 0
    tries = 0
    while placed < hidden_count and tries < hidden_count * 36:
        tries += 1
        pos = _pick_zone_pos(
            rng, cx, cy, world_w, world_h, world_w * 0.11, max_attempts=48
        )
        if pos is None:
            continue
        zones.append(ZoneAnchor(pos[0], pos[1], ZONE_HIDDEN, radius=50))
        placed += 1

    return zones


# -----------------------------------------------------------------------------
# Respawn queue
# -----------------------------------------------------------------------------


# Random respawn delay window. Lower bound = 10 minutes (600s).
# Upper bound = 4 hours (14_400s) so "several hours" is genuinely possible
# without ever pushing past one play session entirely.
RESPAWN_MIN_S = 600.0
RESPAWN_MAX_S = 14400.0


@dataclass
class RespawnEntry:
    """One scheduled respawn. Fires when world_time >= fire_time."""

    anchor_x: int
    anchor_y: int
    zone_kind: str
    fire_time: float

    def to_dict(self) -> Dict:
        return {
            "ax": int(self.anchor_x),
            "ay": int(self.anchor_y),
            "zk": self.zone_kind,
            "ft": float(self.fire_time),
        }

    @staticmethod
    def from_dict(d: Dict) -> "RespawnEntry":
        return RespawnEntry(
            anchor_x=int(d.get("ax", 0)),
            anchor_y=int(d.get("ay", 0)),
            zone_kind=str(d.get("zk", ZONE_ROADSIDE)),
            fire_time=float(d.get("ft", 0.0)),
        )


@dataclass
class LootRespawnQueue:
    """Time-ordered queue of pending respawns. World scene calls .tick(...)."""

    pending: List[RespawnEntry] = field(default_factory=list)

    def schedule(
        self,
        rng: random.Random,
        anchor_xy: Tuple[int, int],
        zone_kind: str,
        world_time_now: float,
    ) -> None:
        delay = rng.uniform(RESPAWN_MIN_S, RESPAWN_MAX_S)
        self.pending.append(
            RespawnEntry(
                anchor_x=int(anchor_xy[0]),
                anchor_y=int(anchor_xy[1]),
                zone_kind=zone_kind,
                fire_time=float(world_time_now + delay),
            )
        )

    def tick(
        self,
        rng: random.Random,
        world_time_now: float,
        chamber_xy: Tuple[float, float],
        world_w: int,
        world_h: int,
        wall_rects_hint: Optional[List[pygame.Rect]],
        existing_loot: List[LootPickup],
        *,
        reachable_mask: Optional[List[List[bool]]] = None,
        tile_size: int = 32,
        object_block_rects: Optional[List[pygame.Rect]] = None,
        workbench_tier_bonus: int = 0,
    ) -> List[LootPickup]:
        """Pop any entries whose timer fired and return new pickups for them.
        Respawned items are placed within the original zone radius but at
        randomised, reachable positions — never the exact same spot, and
        never inside walls or props.
        """
        if not self.pending:
            return []
        now = float(world_time_now)
        ready: List[RespawnEntry] = [r for r in self.pending if r.fire_time <= now]
        if not ready:
            return []
        self.pending = [r for r in self.pending if r.fire_time > now]
        out: List[LootPickup] = []
        for r in ready:
            radius = {
                ZONE_STORE: 70,
                ZONE_CAR: 40,
                ZONE_MILITARY: 90,
                ZONE_HIDDEN: 50,
                ZONE_HOSPITAL: 82,
                ZONE_POLICE: 72,
                ZONE_LAB: 68,
            }.get(r.zone_kind, 60)
            anchor = ZoneAnchor(
                r.anchor_x,
                r.anchor_y,
                r.zone_kind,
                radius=radius,
                tier_boost=tier_boost_for_zone_kind(r.zone_kind),
            )
            pickup = spawn_pickup_at_zone(
                rng,
                anchor,
                chamber_xy,
                world_w,
                world_h,
                wall_rects_hint=wall_rects_hint,
                existing=existing_loot + out,
                reachable_mask=reachable_mask,
                tile_size=tile_size,
                object_block_rects=object_block_rects,
                workbench_tier_bonus=workbench_tier_bonus,
            )
            if pickup is not None:
                out.append(pickup)
            else:
                # Couldn't place — reschedule a short delay instead of dropping.
                self.pending.append(
                    RespawnEntry(
                        anchor_x=r.anchor_x,
                        anchor_y=r.anchor_y,
                        zone_kind=r.zone_kind,
                        fire_time=now + rng.uniform(60.0, 240.0),
                    )
                )
        return out

    def to_list(self) -> List[Dict]:
        return [e.to_dict() for e in self.pending]

    @staticmethod
    def from_list(data: Optional[List[Dict]]) -> "LootRespawnQueue":
        q = LootRespawnQueue()
        if not data:
            return q
        q.pending = [RespawnEntry.from_dict(d) for d in data if isinstance(d, dict)]
        return q
