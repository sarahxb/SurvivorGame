"""
Weapon definitions with progression tiers and slot types.

Tiers (rarity/progression):
  basic    — found close to the chamber (pistol)
  military — mid-range zones, abandoned vehicles, ruined stores (shotgun, smg)
  rare     — far-out / military caches / hidden stashes (rifle, sniper)

Slot types (loadout discipline — player carries at most 3 weapons):
  primary    — main hand: shotguns, SMGs, rifles, snipers
  secondary  — sidearm: pistol
  melee      — last-resort: knife/fists; needs no ammo

The 1/2/3 number keys map to PRIMARY / SECONDARY / MELEE respectively.
Each weapon declares its ammo item id so loot/ammo logic stays in sync.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional


# --- Tier ordering (numeric) used by the loot system ------------------------
TIER_BASIC = 0
TIER_MILITARY = 1
TIER_RARE = 2

# --- Slot types -------------------------------------------------------------
SLOT_PRIMARY = "primary"
SLOT_SECONDARY = "secondary"
SLOT_MELEE = "melee"

# Stable display order — also the keyboard order (1=primary, 2=secondary, 3=melee).
SLOT_ORDER: List[str] = [SLOT_PRIMARY, SLOT_SECONDARY, SLOT_MELEE]


@dataclass(frozen=True)
class Weapon:
    id: str
    name: str
    fire_rate: float  # seconds between shots
    damage: int
    spread: float  # radians (half-cone)
    bullet_speed: float
    ammo_max: int
    pellets: int = 1
    recoil: float = 0.04  # radians kick added to aim (visual)
    trail_interval: float = 0.022
    tier: int = TIER_BASIC
    ammo_item_id: str = "ammo_pistol"
    slot_type: str = SLOT_PRIMARY
    # Melee weapons skip ammo accounting entirely.
    uses_ammo: bool = True


def _all_weapons() -> List[Weapon]:
    return [
        # ---- Melee --------------------------------------------------------
        Weapon(
            id="knife",
            name="Knife",
            fire_rate=0.32,
            damage=22,
            spread=0.02,
            bullet_speed=520.0,
            ammo_max=0,
            pellets=1,
            recoil=0.02,
            trail_interval=0.0,
            tier=TIER_BASIC,
            ammo_item_id="",  # no ammo
            slot_type=SLOT_MELEE,
            uses_ammo=False,
        ),
        # ---- Secondary ----------------------------------------------------
        Weapon(
            id="pistol",
            name="Pistol",
            fire_rate=0.22,
            damage=18,
            spread=0.04,
            bullet_speed=780.0,
            ammo_max=60,
            pellets=1,
            recoil=0.035,
            trail_interval=0.03,
            tier=TIER_BASIC,
            ammo_item_id="ammo_pistol",
            slot_type=SLOT_SECONDARY,
        ),
        # ---- Primary ------------------------------------------------------
        Weapon(
            id="shotgun",
            name="Shotgun",
            fire_rate=0.65,
            damage=11,
            spread=0.28,
            bullet_speed=620.0,
            ammo_max=40,
            pellets=7,
            recoil=0.09,
            trail_interval=0.04,
            tier=TIER_MILITARY,
            ammo_item_id="ammo_shotgun",
            slot_type=SLOT_PRIMARY,
        ),
        Weapon(
            id="smg",
            name="SMG",
            fire_rate=0.06,
            damage=9,
            spread=0.10,
            bullet_speed=820.0,
            ammo_max=120,
            pellets=1,
            recoil=0.020,
            trail_interval=0.014,
            tier=TIER_MILITARY,
            ammo_item_id="ammo_smg",
            slot_type=SLOT_PRIMARY,
        ),
        Weapon(
            id="rifle",
            name="Assault Rifle",
            fire_rate=0.09,
            damage=14,
            spread=0.06,
            bullet_speed=980.0,
            ammo_max=90,
            pellets=1,
            recoil=0.028,
            trail_interval=0.015,
            tier=TIER_RARE,
            ammo_item_id="ammo_rifle",
            slot_type=SLOT_PRIMARY,
        ),
        Weapon(
            id="sniper",
            name="Sniper Rifle",
            fire_rate=1.05,
            damage=78,
            spread=0.005,
            bullet_speed=1380.0,
            ammo_max=12,
            pellets=1,
            recoil=0.14,
            trail_interval=0.010,
            tier=TIER_RARE,
            ammo_item_id="ammo_sniper",
            slot_type=SLOT_PRIMARY,
        ),
    ]


def default_loadout() -> List[Weapon]:
    """Full default weapon list (used as a catalog / fallback)."""
    return _all_weapons()


# Quick lookups -------------------------------------------------------------
WEAPON_CATALOG: Dict[str, Weapon] = {w.id: w for w in _all_weapons()}
WEAPON_ID_TO_AMMO_ITEM: Dict[str, str] = {w.id: w.ammo_item_id for w in _all_weapons()}
WEAPON_ID_TO_TIER: Dict[str, int] = {w.id: w.tier for w in _all_weapons()}
WEAPON_ID_TO_SLOT: Dict[str, str] = {w.id: w.slot_type for w in _all_weapons()}

# Loot-side mapping: pickup item id ("weapon_pistol") <-> weapon id ("pistol").
# The knife is intentionally NOT a world pickup — it's a starter melee.
LOOT_ITEM_TO_WEAPON_ID: Dict[str, str] = {
    "weapon_pistol": "pistol",
    "weapon_shotgun": "shotgun",
    "weapon_smg": "smg",
    "weapon_rifle": "rifle",
    "weapon_sniper": "sniper",
}
WEAPON_ID_TO_LOOT_ITEM: Dict[str, str] = {v: k for k, v in LOOT_ITEM_TO_WEAPON_ID.items()}


def weapons_for_tier(tier: int) -> List[str]:
    return [wid for wid, t in WEAPON_ID_TO_TIER.items() if t == tier]


def weapons_for_slot(slot: str) -> List[str]:
    return [wid for wid, s in WEAPON_ID_TO_SLOT.items() if s == slot]


def survival_starter_weapons() -> List[Weapon]:
    """Brand-new survivor begins with a knife (melee) only."""
    return [WEAPON_CATALOG["knife"]]


def weapons_for_ids(ids: Iterable[str]) -> List[Weapon]:
    """
    Resolve a list of weapon ids → Weapon objects in canonical slot order
    (primary, secondary, melee). Unknown ids are skipped. If the resolved
    list is empty, returns the starter loadout so the player is never
    weaponless (a survival-grade safety net).
    """
    raw: List[Weapon] = []
    seen: set = set()
    for wid in ids:
        if wid in WEAPON_CATALOG and wid not in seen:
            raw.append(WEAPON_CATALOG[wid])
            seen.add(wid)
    if not raw:
        return survival_starter_weapons()
    # Order: primary first, then secondary, then melee. Stable within slot.
    order = {SLOT_PRIMARY: 0, SLOT_SECONDARY: 1, SLOT_MELEE: 2}
    raw.sort(key=lambda w: order.get(w.slot_type, 9))
    return raw


def pick_one_per_slot(ids: Iterable[str]) -> Dict[str, Optional[str]]:
    """
    Given a pool of weapon ids, pick at most one per slot. First-wins per
    slot — useful when seeding a fresh loadout from a stash.
    """
    out: Dict[str, Optional[str]] = {SLOT_PRIMARY: None, SLOT_SECONDARY: None, SLOT_MELEE: None}
    for wid in ids:
        slot = WEAPON_ID_TO_SLOT.get(wid)
        if slot and out.get(slot) is None:
            out[slot] = wid
    return out
