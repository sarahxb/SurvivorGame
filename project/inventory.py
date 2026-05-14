"""
Stackable inventory with slot limits. Used for carried backpack and Chamber stash.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple


class ItemId(str, Enum):
    FOOD = "food"
    WATER = "water"
    MEDKIT = "medkit"
    # Ammo — one type per weapon family. Pistol = basic. SMG/Shotgun = military.
    # Rifle = rare/high-tier. Sniper = rare/high-tier (long cartridge).
    AMMO_PISTOL = "ammo_pistol"
    AMMO_SHOTGUN = "ammo_shotgun"
    AMMO_SMG = "ammo_smg"
    AMMO_RIFLE = "ammo_rifle"
    AMMO_SNIPER = "ammo_sniper"
    # Weapons as world pickups. (Knife is a starter melee, never spawns as loot.)
    WEAPON_KNIFE = "weapon_knife"
    WEAPON_PISTOL = "weapon_pistol"
    WEAPON_SHOTGUN = "weapon_shotgun"
    WEAPON_SMG = "weapon_smg"
    WEAPON_RIFLE = "weapon_rifle"
    WEAPON_SNIPER = "weapon_sniper"
    # Crafting / trade / high-tier expedition haul (not weapons themselves).
    WEAPON_PARTS = "weapon_parts"
    BATTERY = "battery"
    SCRAP = "scrap"
    TECH_MODULE = "tech_module"  # rare pre-war tech — strongest distance gate


# max stack per item type
STACK_LIMITS: Dict[str, int] = {
    ItemId.FOOD: 20,
    ItemId.WATER: 20,
    ItemId.MEDKIT: 10,
    ItemId.AMMO_PISTOL: 120,
    ItemId.AMMO_SHOTGUN: 80,
    ItemId.AMMO_SMG: 200,
    ItemId.AMMO_RIFLE: 150,
    ItemId.AMMO_SNIPER: 30,
    ItemId.WEAPON_KNIFE: 1,
    ItemId.WEAPON_PISTOL: 1,
    ItemId.WEAPON_SHOTGUN: 1,
    ItemId.WEAPON_SMG: 1,
    ItemId.WEAPON_RIFLE: 1,
    ItemId.WEAPON_SNIPER: 1,
    ItemId.WEAPON_PARTS: 40,
    ItemId.BATTERY: 24,
    ItemId.SCRAP: 80,
    ItemId.TECH_MODULE: 12,
}


@dataclass
class Inventory:
    """Slot-based stacks: each slot holds (item_id, count)."""

    max_slots: int = 24
    slots: List[Optional[Tuple[str, int]]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.slots:
            self.slots = [None] * self.max_slots

    def count_item(self, item_id: str) -> int:
        n = 0
        for cell in self.slots:
            if cell and cell[0] == item_id:
                n += cell[1]
        return n

    def _stack_limit(self, item_id: str) -> int:
        return STACK_LIMITS.get(item_id, 99)

    def add(self, item_id: str, amount: int) -> int:
        """Add up to `amount`; return overflow not added."""
        left = amount
        lim = self._stack_limit(item_id)
        # fill existing stacks
        for i, cell in enumerate(self.slots):
            if left <= 0:
                break
            if cell and cell[0] == item_id:
                cur = cell[1]
                room = lim - cur
                if room > 0:
                    take = min(room, left)
                    self.slots[i] = (item_id, cur + take)
                    left -= take
        while left > 0:
            idx = next((j for j, c in enumerate(self.slots) if c is None), None)
            if idx is None:
                break
            take = min(lim, left)
            self.slots[idx] = (item_id, take)
            left -= take
        return left

    def remove(self, item_id: str, amount: int) -> int:
        """Remove up to `amount`; return how many actually removed."""
        need = amount
        removed = 0
        for i, cell in enumerate(self.slots):
            if need <= 0:
                break
            if not cell or cell[0] != item_id:
                continue
            cid, cnt = cell
            take = min(cnt, need)
            newc = cnt - take
            self.slots[i] = (cid, newc) if newc > 0 else None
            need -= take
            removed += take
        return removed

    def to_list(self) -> List[List]:
        """JSON-serializable."""
        out: List[List] = []
        for c in self.slots:
            if c:
                out.append([c[0], c[1]])
            else:
                out.append([])
        return out

    @staticmethod
    def from_list(data: List, max_slots: int = 24) -> "Inventory":
        inv = Inventory(max_slots=max_slots)
        inv.slots = [None] * max_slots
        for i, cell in enumerate(data):
            if i >= max_slots:
                break
            if not cell:
                inv.slots[i] = None
            else:
                inv.slots[i] = (str(cell[0]), int(cell[1]))
        return inv
