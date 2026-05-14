"""
Chamber upgrades — permanent meta-progression tied to the home base.

Each upgrade is purchased with resources from the *chamber* stash (items you
brought back from expeditions). Effects apply on the next run or immediately
in the Chamber UI where noted.
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

# Canonical keys (persisted in SaveGame.chamber_upgrades)
KEY_STORAGE = "storage"
KEY_WORKBENCH = "workbench"
KEY_MEDICAL = "medical"
KEY_GENERATOR = "generator"
KEY_WATER_FILTER = "water_filter"
KEY_RADIO = "radio"

UPGRADE_ORDER: List[str] = [
    KEY_STORAGE,
    KEY_WORKBENCH,
    KEY_MEDICAL,
    KEY_GENERATOR,
    KEY_WATER_FILTER,
    KEY_RADIO,
]

# Display + economy. `cost_per_level` keys: food/water/medkit or ammo_<weaponId>.
UPGRADE_DEFINITIONS: Dict[str, Dict[str, Any]] = {
    KEY_STORAGE: {
        "label": "Storage bay",
        "max": 3,
        "cost_per_level": {"food": 5, "water": 5, "ammo_pistol": 24},
        "desc": "+8 permanent stash slots and +2 carried backpack slots per level.",
    },
    KEY_WORKBENCH: {
        "label": "Weapon workbench",
        "max": 4,
        "cost_per_level": {"ammo_shotgun": 10, "ammo_pistol": 30, "medkit": 1},
        "desc": "Better loot tiers away from home; +12% max carried ammo per level.",
    },
    KEY_MEDICAL: {
        "label": "Medical station",
        "max": 4,
        "cost_per_level": {"medkit": 2, "food": 4},
        "desc": "+15 max HP per level; slow passive healing while in the Chamber.",
    },
    KEY_GENERATOR: {
        "label": "Generator / power",
        "max": 4,
        "cost_per_level": {"ammo_pistol": 40, "water": 6},
        "desc": "Reduces hunger and thirst drain during surface expeditions.",
    },
    KEY_WATER_FILTER: {
        "label": "Water filtration",
        "max": 4,
        "cost_per_level": {"water": 8, "food": 3},
        "desc": "Stronger reduction of thirst drain while exploring.",
    },
    KEY_RADIO: {
        "label": "Radio / scanner",
        "max": 3,
        "cost_per_level": {"ammo_rifle": 12, "ammo_pistol": 25},
        "desc": "Minimap reveals nearby supply zone pings (colour by type).",
    },
}


def migrate_chamber_upgrades(raw: Dict[str, int]) -> Dict[str, int]:
    """Map legacy keys (pre-hub pass) onto the canonical six categories."""
    out = {k: int(raw.get(k, 0)) for k in UPGRADE_ORDER}
    legacy_map = {
        "stash_size": KEY_STORAGE,
        "max_health": KEY_MEDICAL,
        "ammo_capacity": KEY_WORKBENCH,
    }
    for old_k, new_k in legacy_map.items():
        if old_k in raw and raw[old_k]:
            out[new_k] = max(out[new_k], int(raw[old_k]))
    return out


def chamber_stash_slots(upgrades: Dict[str, int]) -> int:
    base = 32
    lv = min(3, int(upgrades.get(KEY_STORAGE, 0)))
    return base + 8 * lv


def expedition_backpack_slots(upgrades: Dict[str, int]) -> int:
    lv = min(3, int(upgrades.get(KEY_STORAGE, 0)))
    return 24 + 2 * lv


def effective_max_health(upgrades: Dict[str, int]) -> int:
    lv = min(4, int(upgrades.get(KEY_MEDICAL, 0)))
    return 100 + 15 * lv


def chamber_passive_heal_per_sec(upgrades: Dict[str, int]) -> float:
    lv = int(upgrades.get(KEY_MEDICAL, 0))
    if lv <= 0:
        return 0.0
    lv = min(4, lv)
    return 0.28 + 0.22 * lv


def hunger_drain_multiplier(upgrades: Dict[str, int]) -> float:
    lv = min(4, int(upgrades.get(KEY_GENERATOR, 0)))
    return 1.0 / (1.0 + 0.15 * lv)


def thirst_drain_multiplier(upgrades: Dict[str, int]) -> float:
    g = min(4, int(upgrades.get(KEY_GENERATOR, 0)))
    w = min(4, int(upgrades.get(KEY_WATER_FILTER, 0)))
    return 1.0 / ((1.0 + 0.11 * g) * (1.0 + 0.16 * w))


def ammo_carry_multiplier(upgrades: Dict[str, int]) -> float:
    lv = min(4, int(upgrades.get(KEY_WORKBENCH, 0)))
    return 1.0 + 0.12 * lv


def workbench_tier_bonus_steps(upgrades: Dict[str, int]) -> int:
    """Extra tier steps for distant loot (capped)."""
    return min(2, int(upgrades.get(KEY_WORKBENCH, 0)))


def radio_zone_ping_budget(upgrades: Dict[str, int]) -> int:
    lv = int(upgrades.get(KEY_RADIO, 0))
    if lv <= 0:
        return 0
    return min(48, 6 + lv * 7)


def loot_zones_for_minimap(
    zones: List[Any], player_world: Tuple[float, float], budget: int
) -> List[Tuple[float, float, str]]:
    """Pick the nearest zone anchors to the player for scanner HUD."""
    if budget <= 0 or not zones:
        return []
    px, py = player_world

    def dist(z: Any) -> float:
        return (float(z.x) - px) ** 2 + (float(z.y) - py) ** 2

    ranked = sorted(zones, key=dist)[:budget]
    return [(float(z.x), float(z.y), str(z.kind)) for z in ranked]
