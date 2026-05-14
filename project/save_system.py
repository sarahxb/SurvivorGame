"""
Persistent JSON saves: carried inventory, chamber stash, survival, weapons,
position, scene — plus the permanent-progression layer (chamber weapon stash,
chamber ammo stash, chamber upgrades) that survives death.

GAMEPLAY LOOP
=============
    prepare in Chamber  -->  explore world  -->  gather loot
        ^                                              |
        |                                              v
    upgrade Chamber  <--  return safely  <--  survive

THE TWO LAYERS OF PROGRESSION
-----------------------------
PERMANENT (lives only in the Chamber, survives death):
    * chamber_weapon_stash  — weapon ids permanently owned
    * chamber_ammo_stash    — ammo permanently stored
    * chamber_stash         — consumables / items permanently stored
    * chamber_upgrades      — six meta categories (storage, workbench, …)

RUN-LOOT (lives on the player during an expedition, LOST ON DEATH):
    * owned_weapon_ids      — weapons the player is currently carrying
    * ammo                  — loaded ammo per weapon family
    * backpack              — consumables / items in the backpack
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from inventory import Inventory

from chamber_progression import (
    UPGRADE_ORDER,
    effective_max_health,
    expedition_backpack_slots,
    migrate_chamber_upgrades,
)


SAVE_VERSION = 2


# Bare-minimum starting kit a survivor respawns with after death — only the
# knife, which never runs out of "ammo". Pistols, etc., must be pulled from
# the chamber weapon stash if they've earned them.
def _post_death_owned_weapons() -> List[str]:
    return ["knife"]


def _post_death_ammo() -> Dict[str, int]:
    return {"pistol": 0, "shotgun": 0, "smg": 0, "rifle": 0, "sniper": 0}


@dataclass
class SaveGame:
    version: int = SAVE_VERSION
    world_seed: int = 0
    scene: str = "chamber"  # "chamber" | "world"
    player_x: float = 0.0
    player_y: float = 0.0
    # Split positions so chamber pixel coords are never reused as open-world coords (and vice versa).
    world_player_x: float = -1.0
    world_player_y: float = -1.0
    chamber_player_x: float = -1.0
    chamber_player_y: float = -1.0
    health: int = 100
    weapon_index: int = 0

    # --- Run-loot layer (LOST ON DEATH) -----------------------------------
    ammo: Dict[str, int] = field(default_factory=dict)
    owned_weapon_ids: List[str] = field(default_factory=lambda: ["knife"])
    backpack: List[List] = field(default_factory=list)

    # --- Permanent layer (SAFE — Chamber-bound) ---------------------------
    # Weapons the player owns permanently. Loadout is drawn from this list.
    chamber_weapon_stash: List[str] = field(default_factory=lambda: ["knife"])
    # Ammo permanently stockpiled in the Chamber. Player can refill from this
    # before each expedition.
    chamber_ammo_stash: Dict[str, int] = field(default_factory=dict)
    # Consumables / items permanently stored in the Chamber.
    chamber_stash: List[List] = field(default_factory=list)
    # Upgrade tiers (placeholder framework — concrete effects added later).
    # Currently tracked but the game just shows the levels in the upgrade UI.
    chamber_upgrades: Dict[str, int] = field(default_factory=dict)

    # --- Survival meters --------------------------------------------------
    hunger: float = 100.0
    thirst: float = 100.0

    # --- World state ------------------------------------------------------
    explored_time: float = 0.0
    world_time_total: float = 0.0
    loot_respawn_queue: List[Dict[str, Any]] = field(default_factory=list)

    # --- Run statistics (lifetime counters survive everything) -----------
    runs_completed: int = 0
    deaths: int = 0
    last_death_summary: Dict[str, Any] = field(default_factory=dict)

    def to_json_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["version"] = SAVE_VERSION
        return d

    @staticmethod
    def from_json_dict(d: Dict[str, Any]) -> "SaveGame":
        scene = str(d.get("scene", "chamber"))
        px = float(d.get("player_x", 0))
        py = float(d.get("player_y", 0))
        wpx = float(d.get("world_player_x", -1))
        wpy = float(d.get("world_player_y", -1))
        cpx = float(d.get("chamber_player_x", -1))
        cpy = float(d.get("chamber_player_y", -1))

        # Legacy saves only had player_x/y for both scenes.
        if "world_player_x" not in d and scene == "world":
            if px > 0 and py > 0 and px < 900 and py < 700:
                wpx, wpy = -1.0, -1.0
            elif px > 0 and py > 0:
                wpx, wpy = px, py
        if "chamber_player_x" not in d and scene == "chamber" and (px > 0 or py > 0):
            cpx, cpy = px, py

        owned = list(d.get("owned_weapon_ids", ["knife"]))
        chamber_stash_weapons = list(d.get("chamber_weapon_stash", []))
        # Legacy migration: pre-v2 saves had no chamber_weapon_stash. Treat any
        # currently-owned weapon as permanent so we don't punish returning players.
        if not chamber_stash_weapons:
            # Always include the starter knife so the player is never weaponless.
            chamber_stash_weapons = list({"knife", *owned})

        # Legacy migration: owned might not include the knife. Ensure it does
        # so the player always has a melee fallback.
        if "knife" not in owned:
            owned = ["knife"] + owned

        return SaveGame(
            version=int(d.get("version", SAVE_VERSION)),
            world_seed=int(d.get("world_seed", 0)),
            scene=scene,
            player_x=px,
            player_y=py,
            world_player_x=wpx,
            world_player_y=wpy,
            chamber_player_x=cpx,
            chamber_player_y=cpy,
            health=int(d.get("health", 100)),
            weapon_index=int(d.get("weapon_index", 0)),
            ammo={str(k): int(v) for k, v in dict(d.get("ammo", {})).items()},
            owned_weapon_ids=owned,
            backpack=list(d.get("backpack", [])),
            chamber_weapon_stash=chamber_stash_weapons,
            chamber_ammo_stash={str(k): int(v) for k, v in dict(d.get("chamber_ammo_stash", {})).items()},
            chamber_stash=list(d.get("chamber_stash", [])),
            chamber_upgrades=migrate_chamber_upgrades(
                {str(k): int(v) for k, v in dict(d.get("chamber_upgrades", {})).items()}
            ),
            hunger=float(d.get("hunger", 100.0)),
            thirst=float(d.get("thirst", 100.0)),
            explored_time=float(d.get("explored_time", 0.0)),
            world_time_total=float(d.get("world_time_total", d.get("explored_time", 0.0))),
            loot_respawn_queue=list(d.get("loot_respawn_queue", [])),
            runs_completed=int(d.get("runs_completed", 0)),
            deaths=int(d.get("deaths", 0)),
            last_death_summary=dict(d.get("last_death_summary", {})),
        )


def default_new_save(world_seed: int) -> SaveGame:
    """
    A brand-new survivor starts in the Chamber with:
      * knife in hand (melee, never runs out)
      * one pistol stored in the chamber weapon stash + a small ammo reserve
      * starter food / water / medkit in the backpack
    The pistol must be equipped from the Chamber stash on the way out.
    """
    return SaveGame(
        world_seed=world_seed,
        scene="chamber",
        player_x=0.0,
        player_y=0.0,
        health=100,
        weapon_index=0,
        ammo={"pistol": 18, "shotgun": 0, "smg": 0, "rifle": 0, "sniper": 0},
        owned_weapon_ids=["knife", "pistol"],
        backpack=_starter_backpack_slots(),
        chamber_weapon_stash=["knife", "pistol"],
        chamber_ammo_stash={"pistol": 24, "shotgun": 0, "smg": 0, "rifle": 0, "sniper": 0},
        chamber_stash=[[] for _ in range(32)],
        chamber_upgrades={k: 0 for k in UPGRADE_ORDER},
        hunger=92.0,
        thirst=92.0,
        explored_time=0.0,
    )


def _starter_backpack_slots() -> List[List]:
    inv = Inventory(max_slots=24)
    inv.add("food", 2)
    inv.add("water", 2)
    inv.add("medkit", 1)
    return inv.to_list()


def save_path(base_dir: str) -> str:
    return os.path.join(base_dir, "savegame.json")


def save_exists(base_dir: str) -> bool:
    return os.path.isfile(save_path(base_dir))


def load_save(base_dir: str) -> Optional[SaveGame]:
    path = save_path(base_dir)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return SaveGame.from_json_dict(data)
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
        return None


def write_save(base_dir: str, sg: SaveGame) -> None:
    path = save_path(base_dir)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(sg.to_json_dict(), f, indent=2)
    os.replace(tmp, path)


def delete_save(base_dir: str) -> None:
    path = save_path(base_dir)
    if os.path.isfile(path):
        try:
            os.remove(path)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Death / safe return semantics
# ---------------------------------------------------------------------------


def _count_backpack_items(slots: List[List]) -> int:
    n = 0
    for cell in slots:
        if cell and len(cell) >= 2:
            try:
                n += int(cell[1])
            except (TypeError, ValueError):
                pass
    return n


def apply_death_penalty(sg: SaveGame) -> None:
    """
    Run-loot layer is destroyed; the permanent (Chamber) layer is untouched.

    LOST:
      * all weapons in owned_weapon_ids that are NOT in chamber_weapon_stash
      * all loaded ammo (ammo dict)
      * all backpack items (emptied — nothing carried survives unless stored in the Chamber)

    PRESERVED:
      * chamber_weapon_stash (permanent weapons)
      * chamber_ammo_stash   (permanent ammo)
      * chamber_stash        (permanent items)
      * chamber_upgrades

    The player respawns in the Chamber. They must re-equip a weapon from the
    stash and grab supplies before the next expedition.
    """
    sg.chamber_upgrades = migrate_chamber_upgrades(sg.chamber_upgrades)
    # Build a death summary first (purely informational — used by death UI).
    lost_weapons = [w for w in sg.owned_weapon_ids if w not in sg.chamber_weapon_stash]
    lost_ammo = sum(int(v) for v in sg.ammo.values() if v)
    lost_items = _count_backpack_items(sg.backpack)
    sg.last_death_summary = {
        "weapons": lost_weapons,
        "ammo": int(lost_ammo),
        "items": int(lost_items),
    }
    sg.deaths += 1

    sg.scene = "chamber"
    sg.player_x = 0.0
    sg.player_y = 0.0
    sg.world_player_x = -1.0
    sg.world_player_y = -1.0
    sg.chamber_player_x = -1.0
    sg.chamber_player_y = -1.0

    # Strip the run-loot layer. Chamber permanent layers are untouched.
    sg.owned_weapon_ids = _post_death_owned_weapons()
    sg.weapon_index = 0
    sg.ammo = _post_death_ammo()
    slots = expedition_backpack_slots(sg.chamber_upgrades)
    sg.backpack = Inventory(max_slots=slots).to_list()
    sg.health = effective_max_health(sg.chamber_upgrades)
    sg.hunger = min(100.0, sg.hunger + 8.0)
    sg.thirst = min(100.0, sg.thirst + 8.0)


def apply_safe_return(sg: SaveGame) -> Dict[str, Any]:
    """
    Called when the player makes it back into the Chamber alive. All weapons
    they were carrying are PROMOTED to the permanent chamber stash, so even
    if they die on the next run, those weapons remain.

    Returns a small summary describing what was promoted (for UI feedback).
    """
    sg.chamber_upgrades = migrate_chamber_upgrades(sg.chamber_upgrades)
    new_weapons: List[str] = []
    for wid in sg.owned_weapon_ids:
        if wid and wid not in sg.chamber_weapon_stash:
            sg.chamber_weapon_stash.append(wid)
            new_weapons.append(wid)
    # Always make sure the knife stays permanent.
    if "knife" not in sg.chamber_weapon_stash:
        sg.chamber_weapon_stash.insert(0, "knife")
    sg.runs_completed += 1
    return {
        "new_weapons": new_weapons,
        "kept_ammo": sum(int(v) for v in sg.ammo.values() if v),
        "kept_items": _count_backpack_items(sg.backpack),
    }
