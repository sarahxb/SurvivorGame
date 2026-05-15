"""
Chamber interior — the player's only true safe zone.

The Chamber is:
  * the respawn location (always — even on death)
  * the permanent storage hub for weapons, ammo, and items (stash survives death)
  * the loadout / preparation room with **physical stations** (desk, crates, locker,
    workbench, med bay, radio, ammo rack) — press **E** at a station for its UI
  * the upgrade workshop (same data as before; better layout and discoverability)

When the player makes it home alive, every weapon they carried is promoted
to the permanent stash (handled by save_system.apply_safe_return before this
scene is created). Inside the Chamber, the player can:

  * pick a loadout (one primary, one secondary, one melee) from the stash
  * transfer items between backpack and item stash (supply crates station)
  * top up loaded ammo from the chamber ammo stash (ammo rack)
  * spend resources on terminal upgrades (workbench / med bay → Upgrades tab)
"""

from __future__ import annotations

import math
import os
from typing import TYPE_CHECKING, Callable, Dict, List, Optional, Tuple

import pygame

from collision import clamp_rect_to_bounds
from inventory import Inventory, ItemId
from lighting_overlay import LightingOverlay
from map import FLOOR_CONCRETE, MapObject, TileMap, WALL_BRICK, WALL_NONE
from player import Player
from save_system import SaveGame, write_save
from chamber_progression import (
    KEY_MEDICAL,
    KEY_STORAGE,
    KEY_WORKBENCH,
    UPGRADE_DEFINITIONS,
    UPGRADE_ORDER,
    ammo_carry_multiplier,
    chamber_passive_heal_per_sec,
    chamber_stash_slots,
    effective_max_health,
    expedition_backpack_slots,
)
from survival_system import SurvivalState
from weapons import (
    SLOT_MELEE,
    SLOT_ORDER,
    SLOT_PRIMARY,
    SLOT_SECONDARY,
    WEAPON_CATALOG,
    WEAPON_ID_TO_SLOT,
    weapons_for_ids,
)

if TYPE_CHECKING:
    from sprite_atlas import SpriteAtlas


# --- Layout helpers --------------------------------------------------------


def build_chamber_interior(atlas: Optional["SpriteAtlas"], tile_size: int = 32) -> TileMap:
    """Bunker room: open living quarter on the left, organized stations + storage on the right."""
    cols, rows = 44, 22
    floor = [[FLOOR_CONCRETE for _ in range(cols)] for _ in range(rows)]
    walls = [[WALL_NONE for _ in range(cols)] for _ in range(rows)]
    for r in range(rows):
        for c in range(cols):
            if r == 0 or r == rows - 1 or c == 0 or c == cols - 1:
                walls[r][c] = WALL_BRICK
    door_c0 = cols // 2 - 2
    for c in range(door_c0, door_c0 + 5):
        walls[rows - 1][c] = WALL_NONE
        floor[rows - 1][c] = FLOOR_CONCRETE

    ts = tile_size
    objs: List[MapObject] = []
    # --- Supply crates zone (cols 22-26) ---
    objs.append(MapObject(pygame.Rect(22 * ts, 4 * ts, ts, ts), "crate", True))
    objs.append(MapObject(pygame.Rect(24 * ts, 4 * ts, ts, ts), "crate", True))
    objs.append(MapObject(pygame.Rect(23 * ts, 5 * ts + 6, ts, ts - 6), "crate", True))
    objs.append(MapObject(pygame.Rect(22 * ts, 7 * ts + 4, 4 * ts, 10), "shelf_unit", False))
    # --- Weapon locker zone (cols 28-30) ---
    objs.append(MapObject(pygame.Rect(28 * ts, 4 * ts + 4, ts + 8, int(ts * 2.2)), "locker", True))
    objs.append(MapObject(pygame.Rect(29 * ts + 12, 4 * ts + 4, ts + 8, int(ts * 2.2)), "locker", True))
    # --- Radio desk zone (cols 32-34) ---
    objs.append(MapObject(pygame.Rect(32 * ts, 4 * ts, int(ts * 2.0), int(ts * 1.2)), "radio_set", False))
    # --- Medical station zone (cols 36-39) ---
    objs.append(MapObject(pygame.Rect(36 * ts, 4 * ts + 6, int(ts * 2.4), int(ts * 1.8)), "medkit_station", False))
    # --- Workbench zone (cols 22-28, lower) ---
    objs.append(MapObject(pygame.Rect(22 * ts, 12 * ts, 7 * ts, ts + 10), "barrier", True))
    # --- Ammo rack zone (cols 13-19) ---
    objs.append(MapObject(pygame.Rect(14 * ts, 13 * ts, 4 * ts, ts // 2 + 4), "shelf_unit", False))
    # --- Misc clutter ---
    objs.append(MapObject(pygame.Rect(36 * ts, 13 * ts, 2 * ts, ts // 2 + 4), "debris", False))
    objs.append(MapObject(pygame.Rect(20 * ts, 14 * ts, 3 * ts, ts // 2 + 6), "barrier", False))
    objs.append(MapObject(pygame.Rect(40 * ts, 10 * ts, ts - 6, ts // 2), "debris", False))
    # --- Left quarter: light clutter (does not block navigation) ---
    objs.append(MapObject(pygame.Rect(5 * ts, 9 * ts, 2 * ts + 10, 10), "shelf_unit", False))
    objs.append(MapObject(pygame.Rect(7 * ts, 14 * ts, ts, ts // 2), "debris", False))
    return TileMap(floor, walls, tile_size=ts, atlas=atlas, objects=objs)


def chamber_default_spawn_xy(tile_size: int = 32) -> Tuple[float, float]:
    """Spawn in the open left zone (away from the south exit trigger)."""
    ts = float(tile_size)
    return (11.5 * ts, 11.0 * ts)


def chamber_spawn_from_surface(tile_size: int = 32) -> Tuple[float, float]:
    """World → Chamber: safe interior spawn (same as default hub spawn)."""
    return chamber_default_spawn_xy(tile_size)


# --- Tabs ------------------------------------------------------------------

TAB_LOADOUT = 0
TAB_WEAPON_STASH = 1
TAB_ITEM_STASH = 2
TAB_AMMO = 3
TAB_UPGRADES = 4
TAB_NAMES = ["Loadout", "Weapons", "Items", "Ammo", "Upgrades"]


_SHORT_ITEM: dict = {
    "food": "Food",
    "water": "Water",
    "medkit": "Medkit",
    "scrap": "Scrap",
    "battery": "Battery",
    "tech_module": "TechMod",
    "weapon_parts": "WepParts",
    "ammo_pistol": "Ammo:Pst",
    "ammo_shotgun": "Ammo:SG",
    "ammo_smg": "Ammo:SMG",
    "ammo_rifle": "Ammo:Rfl",
    "ammo_sniper": "Ammo:Snp",
    "weapon_pistol": "Gun:Pst",
    "weapon_shotgun": "Gun:SG",
    "weapon_smg": "Gun:SMG",
    "weapon_rifle": "Gun:Rfl",
    "weapon_sniper": "Gun:Snp",
}


class ChamberScene:
    """Safe interior: no enemies, full preparation hub, bed save, exit door."""

    @property
    def screen(self) -> pygame.Surface:
        return self._screen_h[0]

    def __init__(
        self,
        screen_holder: List[pygame.Surface],
        clock: pygame.time.Clock,
        project_dir: str,
        assets_dir: str,
        atlas: "SpriteAtlas",
        save: SaveGame,
        on_exit_to_world: Callable[[SaveGame], None],
        font: pygame.font.Font,
        font_small: pygame.font.Font,
        toggle_fullscreen: Optional[Callable[[], None]] = None,
    ) -> None:
        self._screen_h = screen_holder
        self._toggle_fullscreen = toggle_fullscreen
        self.clock = clock
        self.project_dir = project_dir
        self.assets_dir = assets_dir
        self.atlas = atlas
        self.save = save
        self.on_exit_to_world = on_exit_to_world
        self.font = font
        self.font_small = font_small
        self.tile_map = build_chamber_interior(atlas)
        ts = self.tile_map.tile_size
        sx0, sy0 = chamber_default_spawn_xy(ts)
        # Interaction zones (right = workshop / storage; left = bed + command desk).
        self._bed_rect = pygame.Rect(int(1.5 * ts), int(3.5 * ts), int(3.4 * ts), int(2.6 * ts))
        self._station_desk = pygame.Rect(int(2 * ts), int(7 * ts + 4), int(8 * ts), int(2.8 * ts))
        # Each zone is spaced 6+ tiles apart: supply(22-26), locker(27-31), radio(31-35), medical(35-40)
        self._station_supply = pygame.Rect(int(21 * ts), int(3.5 * ts), int(5 * ts), int(4.5 * ts))
        self._station_locker = pygame.Rect(int(27 * ts), int(3.5 * ts), int(4 * ts), int(4.5 * ts))
        self._station_radio = pygame.Rect(int(31 * ts), int(3.5 * ts), int(4 * ts), int(3.5 * ts))
        self._station_medical = pygame.Rect(int(35 * ts), int(3.5 * ts), int(5 * ts), int(4.5 * ts))
        self._station_workbench = pygame.Rect(int(21 * ts), int(11.4 * ts), int(9 * ts), int(2.9 * ts))
        self._station_ammo = pygame.Rect(int(12 * ts), int(12.4 * ts), int(8 * ts), int(3.2 * ts))
        door_x = (self.tile_map.cols // 2 - 2) * ts
        self._exit_rect = pygame.Rect(door_x, (self.tile_map.rows - 2) * ts, ts * 5, ts * 2)
        self._exit_trigger = self._exit_rect.inflate(48, 88).move(0, -40)
        self.player = Player(int(sx0), int(sy0), assets_dir, atlas)
        self.player.rect.center = (int(sx0), int(sy0))
        self._apply_save_to_player()
        self.survival = SurvivalState(hunger=save.hunger, thirst=save.thirst)
        bp_cap = expedition_backpack_slots(save.chamber_upgrades)
        stash_cap = chamber_stash_slots(save.chamber_upgrades)
        self.backpack = Inventory.from_list(save.backpack, max_slots=bp_cap)
        self.stash = Inventory.from_list(save.chamber_stash, max_slots=stash_cap)
        self.camera_x = 0.0
        self.camera_y = 0.0
        self._clamp_camera_to_map()
        self.lighting = LightingOverlay(self.screen.get_width(), self.screen.get_height())
        self.lighting.darkness_alpha = 0
        self.running = True
        self._exit_dwell = 0.0
        self._exit_zone_grace_s = 0.75
        self._med_regen_acc = 0.0
        self._station_popup: Optional[Tuple[str, Tuple[str, ...]]] = None
        self._ambient_ch: Optional[pygame.mixer.Channel] = None
        self._chamber_bgm_via_music = False
        if pygame.mixer.get_init():
            suspense_path = os.path.join(self.assets_dir, "sounds", "suspense.mp3")
            if os.path.isfile(suspense_path):
                try:
                    pygame.mixer.music.load(suspense_path)
                    pygame.mixer.music.set_volume(0.36)
                    pygame.mixer.music.play(-1)
                    self._chamber_bgm_via_music = True
                except pygame.error:
                    self._chamber_bgm_via_music = False
            if not self._chamber_bgm_via_music:
                for rel in ("sounds/chamber_ambient.wav", "sounds/chamber_ambient.ogg"):
                    amb_path = os.path.join(self.assets_dir, rel)
                    if os.path.isfile(amb_path):
                        try:
                            amb = pygame.mixer.Sound(amb_path)
                            amb.set_volume(0.12)
                            self._ambient_ch = amb.play(-1)
                            break
                        except pygame.error:
                            continue

        # UI state ----------------------------------------------------------
        self.terminal_open = False
        self.active_tab = TAB_LOADOUT
        self._loadout_slot_idx = 0  # which slot is selected on loadout tab
        self._weapon_cursor = 0     # cursor in weapon stash list
        self._item_cursor = 0
        self._ammo_cursor = 0
        self._upgrade_cursor = 0
        self._stash_mode = False    # item stash: True=stash row, False=backpack row
        self.closed_to_menu = False
        # Toast / popup feedback (e.g. "stored 3 ammo_shotgun")
        self._toast: List[Tuple[str, float]] = []

        # Welcome banner — show what was promoted on the previous safe return.
        self._safe_return_banner: Optional[Tuple[str, float]] = None
        promoted = list(getattr(save, "_last_safe_return_promotion", []))
        if promoted:
            names = ", ".join(WEAPON_CATALOG[w].name for w in promoted if w in WEAPON_CATALOG)
            if names:
                self._toast.append((f"Stored permanently: {names}", 4.5))

    # ---------------------------------------------------------------------
    # Save <-> player wiring
    # ---------------------------------------------------------------------
    def _apply_save_to_player(self) -> None:
        ts = self.tile_map.tile_size
        cw, ch = float(self.tile_map.pixel_width), float(self.tile_map.pixel_height)
        px = float(self.save.chamber_player_x)
        py = float(self.save.chamber_player_y)
        margin = max(self.player.HITBOX_W, self.player.HITBOX_H) // 2 + 4
        inside = margin <= px <= cw - margin and margin <= py <= ch - margin
        if px < 0 or py < 0 or not inside:
            px, py = chamber_default_spawn_xy(ts)
        probe = self.player.rect.copy()
        probe.center = (int(px), int(py))
        if probe.colliderect(self._exit_trigger):
            px, py = chamber_default_spawn_xy(ts)
        self.player.rect.center = (int(px), int(py))
        mxh = effective_max_health(self.save.chamber_upgrades)
        self.player.health = min(mxh, int(self.save.health))
        self.player.ammo = dict(self.save.ammo)
        self.player.weapons = weapons_for_ids(self.save.owned_weapon_ids)
        self.player.weapon_index = min(int(self.save.weapon_index), max(0, len(self.player.weapons) - 1))
        # In chamber everything is "permanent" — clear the run-loot view.
        self.player.update_run_loot_view(self.save.chamber_weapon_stash)

    def _persist_player_to_save(self) -> None:
        mxh = effective_max_health(self.save.chamber_upgrades)
        self.player.health = min(mxh, self.player.health)
        cx = float(self.player.rect.centerx)
        cy = float(self.player.rect.centery)
        self.save.chamber_player_x = cx
        self.save.chamber_player_y = cy
        self.save.player_x = cx
        self.save.player_y = cy
        self.save.health = int(self.player.health)
        self.save.weapon_index = int(self.player.weapon_index)
        self.save.ammo = dict(self.player.ammo)
        self.save.owned_weapon_ids = [w.id for w in self.player.weapons]
        self.save.hunger = float(self.survival.hunger)
        self.save.thirst = float(self.survival.thirst)
        self.save.backpack = self.backpack.to_list()
        self.save.chamber_stash = self.stash.to_list()
        self.save.scene = "chamber"

    def _auto_save(self) -> None:
        self._persist_player_to_save()
        write_save(self.project_dir, self.save)

    def _complete_exit_to_world(self) -> None:
        self._persist_player_to_save()
        self.save.world_player_x = -1.0
        self.save.world_player_y = -1.0
        self.save.scene = "world"
        write_save(self.project_dir, self.save)
        self._stop_ambient()
        self.on_exit_to_world(self.save)
        self.running = False

    def _stop_ambient(self) -> None:
        if self._chamber_bgm_via_music:
            try:
                pygame.mixer.music.stop()
            except pygame.error:
                pass
            self._chamber_bgm_via_music = False
        if self._ambient_ch is not None:
            try:
                self._ambient_ch.stop()
            except Exception:
                pass
            self._ambient_ch = None

    def _open_terminal_at(self, tab: int, upgrade_focus: Optional[str] = None) -> None:
        self.terminal_open = True
        self._station_popup = None
        self.active_tab = tab
        if upgrade_focus and upgrade_focus in UPGRADE_ORDER:
            self._upgrade_cursor = UPGRADE_ORDER.index(upgrade_focus)

    def _try_use_stations(self) -> bool:
        """E while near a station: open the right terminal tab or a small popup."""
        p = self.player.rect.inflate(10, 12)
        if p.colliderect(self._station_desk):
            self.terminal_open = not self.terminal_open
            if self.terminal_open:
                self.active_tab = TAB_LOADOUT
            self._station_popup = None
            return True
        if p.colliderect(self._station_supply):
            self._open_terminal_at(TAB_ITEM_STASH)
            self._stash_mode = False
            self._item_cursor = 0
            return True
        if p.colliderect(self._station_locker):
            self._open_terminal_at(TAB_WEAPON_STASH)
            self._weapon_cursor = 0
            return True
        if p.colliderect(self._station_workbench):
            self._open_terminal_at(TAB_UPGRADES, KEY_WORKBENCH)
            return True
        if p.colliderect(self._station_medical):
            self._open_terminal_at(TAB_UPGRADES, KEY_MEDICAL)
            return True
        if p.colliderect(self._station_radio):
            self.terminal_open = False
            self._station_popup = (
                "Radio / scanner desk",
                (
                    "Bandsweep: … crackle … carrier faint on 121.5.",
                    "Permanent upgrades for the scanner live under Upgrades (radio line).",
                    "Stash ammo & scrap here between runs — it survives death.",
                    "E / ESC — close",
                ),
            )
            return True
        if p.colliderect(self._station_ammo):
            self._open_terminal_at(TAB_AMMO)
            return True
        return False

    # ---------------------------------------------------------------------
    # Toast (transient on-screen feedback)
    # ---------------------------------------------------------------------
    def _toast_say(self, text: str, duration: float = 2.4) -> None:
        self._toast.append((text, duration))
        if len(self._toast) > 4:
            self._toast = self._toast[-4:]

    def _tick_toasts(self, dt: float) -> None:
        self._toast = [(t, d - dt) for t, d in self._toast if d - dt > 0]

    # ---------------------------------------------------------------------
    # Input
    # ---------------------------------------------------------------------
    def handle_events(self) -> None:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self._auto_save()
                self._stop_ambient()
                self.closed_to_menu = True
                self.running = False
            elif event.type == pygame.KEYDOWN:
                mods = pygame.key.get_mods()
                if event.key == pygame.K_F11 or (
                    event.key == pygame.K_RETURN and (mods & pygame.KMOD_ALT)
                ):
                    if self._toggle_fullscreen:
                        self._toggle_fullscreen()
                    continue
                if event.key == pygame.K_ESCAPE:
                    if self._station_popup is not None:
                        self._station_popup = None
                    elif self.terminal_open:
                        self.terminal_open = False
                    else:
                        self._auto_save()
                        self._stop_ambient()
                        self.closed_to_menu = True
                        self.running = False
                elif event.key == pygame.K_e:
                    if self._station_popup is not None:
                        self._station_popup = None
                    elif self.player.rect.colliderect(self._bed_rect):
                        self._auto_save()
                        self._toast_say("Saved.")
                    elif self._try_use_stations():
                        pass
                elif self.terminal_open and not self._station_popup:
                    self._handle_terminal_key(event.key)

    def _handle_terminal_key(self, key: int) -> None:
        # Tab cycling
        if key == pygame.K_TAB:
            self.active_tab = (self.active_tab + 1) % len(TAB_NAMES)
            return
        if key in (pygame.K_LEFTBRACKET, pygame.K_q):
            self.active_tab = (self.active_tab - 1) % len(TAB_NAMES)
            return
        if key in (pygame.K_RIGHTBRACKET,):
            self.active_tab = (self.active_tab + 1) % len(TAB_NAMES)
            return
        if self.active_tab == TAB_LOADOUT:
            self._loadout_keys(key)
        elif self.active_tab == TAB_WEAPON_STASH:
            self._weapon_stash_keys(key)
        elif self.active_tab == TAB_ITEM_STASH:
            self._item_stash_keys(key)
        elif self.active_tab == TAB_AMMO:
            self._ammo_keys(key)
        elif self.active_tab == TAB_UPGRADES:
            self._upgrade_keys(key)

    # --- Tab: Loadout -----------------------------------------------------
    def _loadout_keys(self, key: int) -> None:
        if key in (pygame.K_LEFT, pygame.K_a):
            self._loadout_slot_idx = (self._loadout_slot_idx - 1) % len(SLOT_ORDER)
        elif key in (pygame.K_RIGHT, pygame.K_d):
            self._loadout_slot_idx = (self._loadout_slot_idx + 1) % len(SLOT_ORDER)
        elif key in (pygame.K_RETURN, pygame.K_SPACE):
            self._cycle_loadout_slot(forward=True)
        elif key in (pygame.K_DOWN, pygame.K_s):
            self._cycle_loadout_slot(forward=True)
        elif key in (pygame.K_UP, pygame.K_w):
            self._cycle_loadout_slot(forward=False)
        elif key == pygame.K_x:
            # Unequip the selected slot.
            slot = SLOT_ORDER[self._loadout_slot_idx]
            self.player.weapons = [w for w in self.player.weapons if w.slot_type != slot]
            self.player.weapon_index = min(self.player.weapon_index, max(0, len(self.player.weapons) - 1))
            self._toast_say(f"Unequipped {slot}.")

    def _cycle_loadout_slot(self, forward: bool) -> None:
        slot = SLOT_ORDER[self._loadout_slot_idx]
        # Choices = stash weapons for this slot, plus None (unequipped)
        stash_for_slot = [wid for wid in self.save.chamber_weapon_stash if WEAPON_ID_TO_SLOT.get(wid) == slot]
        # Stable order by id
        stash_for_slot.sort()
        current = self.player.weapons_by_slot().get(slot)
        current_id = current.id if current else None
        choices: List[Optional[str]] = [None] + stash_for_slot
        try:
            idx = choices.index(current_id)
        except ValueError:
            idx = 0
        idx = (idx + (1 if forward else -1)) % len(choices)
        new_id = choices[idx]
        self._set_loadout_slot(slot, new_id)

    def _set_loadout_slot(self, slot: str, weapon_id: Optional[str]) -> None:
        ids = [w.id for w in self.player.weapons if w.slot_type != slot]
        if weapon_id:
            ids.append(weapon_id)
        self.player.equip_weapons_by_ids(ids)
        if weapon_id:
            self._toast_say(f"Equipped {WEAPON_CATALOG[weapon_id].name}.")
        else:
            self._toast_say(f"{slot.capitalize()} slot cleared.")

    # --- Tab: Weapon Stash -----------------------------------------------
    def _weapon_stash_keys(self, key: int) -> None:
        # Combined list: stash weapons (permanent). Player can equip one with ENTER.
        weapons = sorted(set(self.save.chamber_weapon_stash))
        if not weapons:
            return
        if key in (pygame.K_UP, pygame.K_w):
            self._weapon_cursor = (self._weapon_cursor - 1) % len(weapons)
        elif key in (pygame.K_DOWN, pygame.K_s):
            self._weapon_cursor = (self._weapon_cursor + 1) % len(weapons)
        elif key in (pygame.K_RETURN, pygame.K_SPACE):
            wid = weapons[self._weapon_cursor]
            slot = WEAPON_ID_TO_SLOT.get(wid)
            if slot:
                self._set_loadout_slot(slot, wid)

    # --- Tab: Item Stash --------------------------------------------------
    def _item_stash_keys(self, key: int) -> None:
        if key == pygame.K_LSHIFT or key == pygame.K_RSHIFT:
            return
        if key == pygame.K_LEFT:
            self._item_cursor = max(0, self._item_cursor - 1)
        elif key == pygame.K_RIGHT:
            limit = len(self.stash.slots) - 1 if self._stash_mode else len(self.backpack.slots) - 1
            self._item_cursor = min(limit, self._item_cursor + 1)
        elif key == pygame.K_UP:
            self._stash_mode = False  # backpack is the top row
        elif key == pygame.K_DOWN:
            self._stash_mode = True   # stash is the bottom row
        elif key == pygame.K_RETURN:
            self._transfer_one(all_of_stack=False)
        elif key == pygame.K_LSHIFT:
            pass
        elif key == pygame.K_a:  # "All" — transfer the whole stack
            self._transfer_one(all_of_stack=True)

    def _transfer_one(self, all_of_stack: bool = False) -> None:
        src = self.stash if self._stash_mode else self.backpack
        dst = self.backpack if self._stash_mode else self.stash
        if self._item_cursor >= len(src.slots):
            return
        cell = src.slots[self._item_cursor]
        if not cell:
            return
        item_id, cnt = cell
        if cnt <= 0:
            return
        amount = cnt if all_of_stack else 1
        overflow = dst.add(item_id, amount)
        moved = amount - overflow
        if moved > 0:
            src.remove(item_id, moved)
            direction = "→ backpack" if self._stash_mode else "→ stash"
            self._toast_say(f"{item_id} x{moved} {direction}")

    # --- Tab: Ammo --------------------------------------------------------
    def _ammo_keys(self, key: int) -> None:
        # Top up loaded ammo from the chamber ammo stash.
        # Cursor selects a weapon family (those that use ammo).
        ammo_kinds = self._ammo_kinds()
        if not ammo_kinds:
            return
        if key in (pygame.K_UP, pygame.K_w):
            self._ammo_cursor = (self._ammo_cursor - 1) % len(ammo_kinds)
        elif key in (pygame.K_DOWN, pygame.K_s):
            self._ammo_cursor = (self._ammo_cursor + 1) % len(ammo_kinds)
        elif key in (pygame.K_RETURN, pygame.K_SPACE):
            self._refill_one_ammo(ammo_kinds[self._ammo_cursor], full=False)
        elif key == pygame.K_a:
            self._refill_one_ammo(ammo_kinds[self._ammo_cursor], full=True)
        elif key == pygame.K_LSHIFT:
            self._deposit_carried_ammo(ammo_kinds[self._ammo_cursor])

    def _ammo_kinds(self) -> List[str]:
        return [wid for wid, w in WEAPON_CATALOG.items() if w.uses_ammo]

    def _refill_one_ammo(self, weapon_id: str, full: bool) -> None:
        weapon = WEAPON_CATALOG.get(weapon_id)
        if not weapon:
            return
        carried = self.player.ammo.get(weapon_id, 0)
        mult = ammo_carry_multiplier(self.save.chamber_upgrades)
        cap = int(weapon.ammo_max * 3 * mult)
        stash = self.save.chamber_ammo_stash.get(weapon_id, 0)
        if stash <= 0 or carried >= cap:
            return
        amount = (cap - carried) if full else min(weapon.ammo_max // 2, cap - carried)
        amount = min(amount, stash)
        if amount <= 0:
            return
        self.save.chamber_ammo_stash[weapon_id] = stash - amount
        self.player.ammo[weapon_id] = carried + amount
        self._toast_say(f"Loaded {amount} {weapon.name} ammo.")

    def _deposit_carried_ammo(self, weapon_id: str) -> None:
        carried = self.player.ammo.get(weapon_id, 0)
        if carried <= 0:
            return
        self.save.chamber_ammo_stash[weapon_id] = self.save.chamber_ammo_stash.get(weapon_id, 0) + carried
        self.player.ammo[weapon_id] = 0
        self._toast_say(f"Stored {carried} {weapon_id} ammo.")

    # --- Tab: Upgrades ----------------------------------------------------
    def _upgrade_keys(self, key: int) -> None:
        if not UPGRADE_ORDER:
            return
        if key in (pygame.K_UP, pygame.K_w):
            self._upgrade_cursor = (self._upgrade_cursor - 1) % len(UPGRADE_ORDER)
        elif key in (pygame.K_DOWN, pygame.K_s):
            self._upgrade_cursor = (self._upgrade_cursor + 1) % len(UPGRADE_ORDER)
        elif key in (pygame.K_RETURN, pygame.K_SPACE):
            self._try_upgrade(UPGRADE_ORDER[self._upgrade_cursor])

    def _try_upgrade(self, key_name: str) -> None:
        spec = UPGRADE_DEFINITIONS[key_name]
        cur_lvl = int(self.save.chamber_upgrades.get(key_name, 0))
        if cur_lvl >= int(spec["max"]):
            self._toast_say(f"{spec['label']} is fully upgraded.")
            return
        # Try paying the cost from the chamber item stash + ammo stash.
        cost: Dict[str, int] = dict(spec["cost_per_level"])  # type: ignore
        # Check availability
        for item_id, need in cost.items():
            have = self._stash_have(item_id)
            if have < need:
                self._toast_say(f"Need {need} {item_id} (have {have}).")
                return
        # Deduct
        for item_id, need in cost.items():
            self._stash_consume(item_id, need)
        self.save.chamber_upgrades[key_name] = cur_lvl + 1
        if key_name == KEY_STORAGE:
            new_stash = chamber_stash_slots(self.save.chamber_upgrades)
            self.stash = Inventory.from_list(self.stash.to_list(), max_slots=new_stash)
            new_bp = expedition_backpack_slots(self.save.chamber_upgrades)
            self.backpack = Inventory.from_list(self.backpack.to_list(), max_slots=new_bp)
        mxh = effective_max_health(self.save.chamber_upgrades)
        self.player.health = min(self.player.health, mxh)
        self._toast_say(f"{spec['label']} -> level {cur_lvl + 1}")

    def _stash_have(self, item_id: str) -> int:
        if item_id.startswith("ammo_"):
            wid = item_id.replace("ammo_", "")
            return int(self.save.chamber_ammo_stash.get(wid, 0))
        return self.stash.count_item(item_id)

    def _stash_consume(self, item_id: str, amount: int) -> None:
        if item_id.startswith("ammo_"):
            wid = item_id.replace("ammo_", "")
            cur = int(self.save.chamber_ammo_stash.get(wid, 0))
            self.save.chamber_ammo_stash[wid] = max(0, cur - amount)
        else:
            self.stash.remove(item_id, amount)

    # ---------------------------------------------------------------------
    # Consumables (using carried items, like in the world)
    # ---------------------------------------------------------------------
    def _consume_if_possible(self, item: str) -> bool:
        if self.backpack.remove(item, 1) >= 1:
            return True
        return False

    # ---------------------------------------------------------------------
    # Per-frame update
    # ---------------------------------------------------------------------
    def update(self, dt: float) -> None:
        keys = pygame.key.get_pressed()
        mx = self.player.rect.centerx + int(math.cos(self.player.angle) * 200)
        my = self.player.rect.centery + int(math.sin(self.player.angle) * 200)
        self.survival.update(dt, in_safe_zone=True)
        mxh = effective_max_health(self.save.chamber_upgrades)
        reg = chamber_passive_heal_per_sec(self.save.chamber_upgrades)
        if reg > 0.0 and not self.terminal_open and self.player.health < mxh:
            self._med_regen_acc += reg * dt
            if self._med_regen_acc >= 1.0:
                heal = int(self._med_regen_acc)
                self._med_regen_acc -= float(heal)
                self.player.health = min(mxh, self.player.health + heal)
        self.player.health = min(mxh, self.player.health)
        # Chamber slowly satiates hunger/thirst (it's home, after all).
        self.survival.hunger = min(100.0, self.survival.hunger + 0.02 * dt)
        self.survival.thirst = min(100.0, self.survival.thirst + 0.02 * dt)
        if not self.terminal_open:
            if keys[pygame.K_q] and self._consume_if_possible(ItemId.FOOD.value):
                self.survival.eat(38)
            if keys[pygame.K_r] and self._consume_if_possible(ItemId.WATER.value):
                self.survival.drink(42)
            if keys[pygame.K_f] and self._consume_if_possible(ItemId.MEDKIT.value):
                mxh = effective_max_health(self.save.chamber_upgrades)
                self.player.health = min(mxh, self.player.health + 34)
            self.player.speed_multiplier = 1.0
            self.player.update(dt, keys, (mx, my), None, tile_map=self.tile_map)
        # When the terminal is open we just skip the player tick — the
        # character stands still, the cursor keys all go to the UI.
        margin = max(self.player.HITBOX_W, self.player.HITBOX_H) // 2 + 2
        clamp_rect_to_bounds(
            self.player.rect,
            margin,
            margin,
            self.tile_map.pixel_width - margin,
            self.tile_map.pixel_height,
        )
        if self.terminal_open:
            self._exit_dwell = 0.0
        elif self._exit_zone_grace_s > 0.0:
            self._exit_zone_grace_s = max(0.0, self._exit_zone_grace_s - dt)
            self._exit_dwell = 0.0
        elif self.player.rect.colliderect(self._exit_trigger):
            self._exit_dwell += dt
            if self._exit_dwell >= 0.45:
                self._complete_exit_to_world()
        else:
            self._exit_dwell = 0.0
        self.lighting.update(dt)
        self._tick_toasts(dt)
        sw, sh = self.screen.get_width(), self.screen.get_height()
        mw, mh = self.tile_map.pixel_width, self.tile_map.pixel_height
        if mw > sw or mh > sh:
            self.camera_x += (self.player.rect.centerx - sw // 2 - self.camera_x) * min(1.0, 10.0 * dt)
            self.camera_y += (self.player.rect.centery - sh // 2 - self.camera_y) * min(1.0, 10.0 * dt)
        self._clamp_camera_to_map()

    def _clamp_camera_to_map(self) -> None:
        sw, sh = self.screen.get_width(), self.screen.get_height()
        mw, mh = self.tile_map.pixel_width, self.tile_map.pixel_height
        if mw <= sw:
            self.camera_x = (mw - sw) / 2.0
        else:
            max_x = mw - sw
            self.camera_x = max(0.0, min(self.camera_x, float(max_x)))
        if mh <= sh:
            self.camera_y = (mh - sh) / 2.0
        else:
            max_y = mh - sh
            self.camera_y = max(0.0, min(self.camera_y, float(max_y)))

    def _cam(self):
        class C:
            pass

        c = C()

        def w2s(wx: float, wy: float) -> Tuple[int, int]:
            return int(wx - self.camera_x), int(wy - self.camera_y)

        c.world_to_screen = w2s
        return c

    # ---------------------------------------------------------------------
    # Drawing
    # ---------------------------------------------------------------------
    def draw(self) -> None:
        self.screen.fill((28, 30, 36))
        cam = self._cam()
        self.tile_map.draw(self.screen, cam)
        self._draw_chamber_atmosphere(cam)
        self.player.draw(self.screen, cam)
        self._draw_interaction_hints(cam)
        self._draw_status_hud()
        if self._station_popup is not None:
            self._draw_station_popup()
        if self.terminal_open:
            self._draw_terminal()
        self._draw_toasts()
        pygame.display.flip()

    def _draw_chamber_atmosphere(self, cam) -> None:
        """Subtle bunker lighting / floor variation (right-side workshop read)."""
        ts = self.tile_map.tile_size
        for (cx, cy), alpha in (
            ((31, 6), 22),
            ((28, 11), 16),
            ((34, 12), 14),
            ((10, 10), 12),
        ):
            wx, wy = cx * ts + ts // 2, cy * ts + ts // 2
            sx, sy = cam.world_to_screen(wx, wy)
            s = pygame.Surface((ts * 2 + 8, ts * 2 + 8), pygame.SRCALPHA)
            s.fill((0, 0, 0, 0))
            pygame.draw.circle(s, (255, 210, 160, alpha), (s.get_width() // 2, s.get_height() // 2), ts + 6)
            self.screen.blit(s, (sx - s.get_width() // 2, sy - s.get_height() // 2))

    def _draw_interaction_hints(self, cam) -> None:
        """No colored hitbox rectangles around stations — only text when near. Icons: `_draw_station_sprites`."""
        pr = self.player.rect.inflate(72, 72)

        def hint_if_near(r: pygame.Rect, label: str) -> None:
            if not pr.colliderect(r):
                return
            x, y = cam.world_to_screen(r.x, r.y)
            t = self.font_small.render(label, True, (220, 225, 240))
            self.screen.blit(t, (x, max(4, y - 22)))

        hint_if_near(self._bed_rect, "Bed — E save")
        hint_if_near(self._station_desk, "Command desk — E terminal")
        hint_if_near(self._station_supply, "Supply — E item stash")
        hint_if_near(self._station_locker, "Locker — E weapons")
        hint_if_near(self._station_workbench, "Workbench — E upgrades")
        hint_if_near(self._station_medical, "Med bay — E upgrades")
        hint_if_near(self._station_radio, "Radio — E readout")
        hint_if_near(self._station_ammo, "Ammo rack — E ammo")
        if pr.colliderect(self._exit_trigger.inflate(24, 24)):
            ex, ey = cam.world_to_screen(self._exit_rect.x, self._exit_rect.y)
            et = self.font_small.render("Expedition — stand in south zone", True, (200, 235, 210))
            self.screen.blit(et, (ex, max(4, ey - 22)))

        self._draw_station_sprites(cam)

    def _draw_station_sprites(self, cam) -> None:
        """Simple procedural icons at each station center (not zone-outline boxes)."""
        def _icon_center(r: pygame.Rect) -> Tuple[int, int]:
            wx, wy = r.centerx, r.centery
            return cam.world_to_screen(float(wx), float(wy))

        # ---- Bed (pillows) ----
        bx, by = _icon_center(self._bed_rect)
        pygame.draw.rect(self.screen, (100, 120, 160), pygame.Rect(bx - 18, by - 8, 36, 18), border_radius=4)
        pygame.draw.ellipse(self.screen, (180, 190, 220), pygame.Rect(bx - 14, by - 5, 12, 10))
        pygame.draw.ellipse(self.screen, (180, 190, 220), pygame.Rect(bx + 2, by - 5, 12, 10))
        t = self.font_small.render("BED", True, (200, 215, 245))
        self.screen.blit(t, (bx - t.get_width() // 2, by + 14))

        # ---- Command desk (monitor + keyboard) ----
        dx, dy = _icon_center(self._station_desk)
        pygame.draw.rect(self.screen, (50, 60, 80), pygame.Rect(dx - 18, dy - 14, 36, 22), border_radius=3)
        pygame.draw.rect(self.screen, (80, 200, 120), pygame.Rect(dx - 14, dy - 10, 28, 14))
        pygame.draw.rect(self.screen, (60, 70, 90), pygame.Rect(dx - 10, dy + 10, 20, 4), border_radius=2)
        t = self.font_small.render("DESK", True, (200, 220, 175))
        self.screen.blit(t, (dx - t.get_width() // 2, dy + 20))

        # ---- Supply crates (box with X) ----
        cx_, cy_ = _icon_center(self._station_supply)
        pygame.draw.rect(self.screen, (120, 90, 50), pygame.Rect(cx_ - 14, cy_ - 12, 28, 22), border_radius=3)
        pygame.draw.line(self.screen, (80, 60, 30), (cx_ - 14, cy_ - 12), (cx_ + 14, cy_ + 10), 2)
        pygame.draw.line(self.screen, (80, 60, 30), (cx_ + 14, cy_ - 12), (cx_ - 14, cy_ + 10), 2)
        pygame.draw.rect(self.screen, (80, 60, 30), pygame.Rect(cx_ - 14, cy_ - 12, 28, 22), 2, border_radius=3)
        t = self.font_small.render("ITEMS", True, (160, 200, 255))
        self.screen.blit(t, (cx_ - t.get_width() // 2, cy_ + 16))

        # ---- Weapon locker (tall rect + vertical line) ----
        lx, ly = _icon_center(self._station_locker)
        pygame.draw.rect(self.screen, (60, 70, 85), pygame.Rect(lx - 12, ly - 20, 24, 34), border_radius=3)
        pygame.draw.line(self.screen, (100, 115, 140), (lx, ly - 20), (lx, ly + 14), 1)
        pygame.draw.circle(self.screen, (200, 180, 100), (lx + 8, ly - 4), 3)
        t = self.font_small.render("LOCKER", True, (255, 200, 140))
        self.screen.blit(t, (lx - t.get_width() // 2, ly + 18))

        # ---- Radio desk (circle = dial + antenna) ----
        rx_, ry_ = _icon_center(self._station_radio)
        pygame.draw.rect(self.screen, (35, 45, 60), pygame.Rect(rx_ - 16, ry_ - 8, 32, 18), border_radius=4)
        pygame.draw.circle(self.screen, (80, 160, 240), (rx_ - 4, ry_ + 1), 6)
        pygame.draw.circle(self.screen, (30, 40, 55), (rx_ - 4, ry_ + 1), 3)
        pygame.draw.line(self.screen, (150, 170, 200), (rx_ + 10, ry_ - 8), (rx_ + 14, ry_ - 18), 2)
        t = self.font_small.render("RADIO", True, (160, 200, 240))
        self.screen.blit(t, (rx_ - t.get_width() // 2, ry_ + 14))

        # ---- Medical bay (white cross) ----
        mx_, my_ = _icon_center(self._station_medical)
        pygame.draw.rect(self.screen, (30, 80, 70), pygame.Rect(mx_ - 16, my_ - 14, 32, 26), border_radius=4)
        pygame.draw.rect(self.screen, (220, 240, 235), pygame.Rect(mx_ - 3, my_ - 10, 6, 18))
        pygame.draw.rect(self.screen, (220, 240, 235), pygame.Rect(mx_ - 10, my_ - 3, 20, 6))
        t = self.font_small.render("MED BAY", True, (120, 220, 190))
        self.screen.blit(t, (mx_ - t.get_width() // 2, my_ + 16))

        # ---- Workbench (wrench silhouette) ----
        wx_, wy_ = _icon_center(self._station_workbench)
        pygame.draw.rect(self.screen, (70, 55, 35), pygame.Rect(wx_ - 20, wy_ - 8, 40, 14), border_radius=3)
        pygame.draw.line(self.screen, (200, 160, 80), (wx_ - 12, wy_ - 6), (wx_ + 12, wy_ + 6), 3)
        pygame.draw.line(self.screen, (200, 160, 80), (wx_ - 12, wy_ + 6), (wx_ + 12, wy_ - 6), 3)
        t = self.font_small.render("WORKBENCH", True, (210, 170, 120))
        self.screen.blit(t, (wx_ - t.get_width() // 2, wy_ + 12))

        # ---- Ammo rack (bullet shapes) ----
        ax_, ay_ = _icon_center(self._station_ammo)
        for i, col in enumerate([(200, 200, 120), (180, 180, 100), (220, 210, 130)]):
            bx2 = ax_ - 10 + i * 10
            pygame.draw.rect(self.screen, col, pygame.Rect(bx2, ay_ - 12, 6, 16), border_radius=2)
            pygame.draw.ellipse(self.screen, (240, 230, 160), pygame.Rect(bx2, ay_ - 14, 6, 6))
        t = self.font_small.render("AMMO", True, (230, 220, 160))
        self.screen.blit(t, (ax_ - t.get_width() // 2, ay_ + 10))

    def _draw_station_popup(self) -> None:
        if self._station_popup is None:
            return
        title, lines = self._station_popup
        sw, sh = self.screen.get_width(), self.screen.get_height()
        panel_w, panel_h = 520, 36 + len(lines) * 22 + 28
        x0 = (sw - panel_w) // 2
        y0 = (sh - panel_h) // 2
        panel = pygame.Surface((panel_w, panel_h), pygame.SRCALPHA)
        panel.fill((12, 14, 22, 245))
        pygame.draw.rect(panel, (100, 120, 150), panel.get_rect(), 1, border_radius=8)
        self.screen.blit(panel, (x0, y0))
        self.screen.blit(self.font.render(title, True, (240, 245, 255)), (x0 + 18, y0 + 14))
        y = y0 + 48
        for line in lines:
            self.screen.blit(self.font_small.render(line, True, (210, 215, 230)), (x0 + 18, y))
            y += 22

    def _draw_status_hud(self) -> None:
        """Compact bottom-left panel: HP/hunger/thirst bars + loadout line."""
        sw, sh = self.screen.get_width(), self.screen.get_height()
        pad = 10
        bar_w, bar_h = 130, 10
        label_w = 38
        panel_w = label_w + bar_w + 60  # label + bar + value text
        line_h = 20
        max_hp = effective_max_health(self.save.chamber_upgrades)

        bars = [
            ("HP",    self.player.health / max(1, max_hp),  (200, 70, 85),  f"{self.player.health}/{max_hp}"),
            ("Food",  self.survival.hunger / 100.0,          (190, 130, 70), f"{self.survival.hunger:.0f}"),
            ("Water", self.survival.thirst / 100.0,          (70, 130, 200), f"{self.survival.thirst:.0f}"),
        ]

        loadout_txt = f"Loadout: {self._loadout_summary()}"
        hint_txt = "E:stații  ·  Sud=ieșire  ·  ESC=meniu"
        extra_lines = [loadout_txt, hint_txt]

        panel_h = pad * 2 + len(bars) * line_h + 6 + len(extra_lines) * 16
        x0, y0 = 8, sh - panel_h - 8

        bg = pygame.Surface((panel_w, panel_h), pygame.SRCALPHA)
        bg.fill((8, 10, 16, 215))
        pygame.draw.rect(bg, (55, 65, 85), bg.get_rect(), 1, border_radius=5)
        self.screen.blit(bg, (x0, y0))

        y = y0 + pad
        for label, fill, color, val_text in bars:
            lbl = self.font_small.render(label, True, (170, 180, 200))
            self.screen.blit(lbl, (x0 + pad, y))
            bx = x0 + pad + label_w
            bar_rect = pygame.Rect(bx, y + 1, bar_w, bar_h)
            pygame.draw.rect(self.screen, (28, 30, 38), bar_rect, border_radius=3)
            pygame.draw.rect(self.screen, (12, 14, 18), bar_rect, 1, border_radius=3)
            inner_w = max(0, int(bar_w * max(0.0, min(1.0, fill))))
            if inner_w > 0:
                pygame.draw.rect(self.screen, color, pygame.Rect(bx, y + 1, inner_w, bar_h), border_radius=3)
            vt = self.font_small.render(val_text, True, (215, 220, 235))
            self.screen.blit(vt, (bx + bar_w + 6, y - 1))
            y += line_h

        y += 4
        for txt in extra_lines:
            t = self.font_small.render(txt, True, (160, 170, 195))
            self.screen.blit(t, (x0 + pad, y))
            y += 16

    def _loadout_summary(self) -> str:
        by_slot = self.player.weapons_by_slot()
        parts = []
        for slot in SLOT_ORDER:
            w = by_slot.get(slot)
            if w:
                ammo_part = f" ({self.player.ammo.get(w.id, 0)})" if w.uses_ammo else ""
                parts.append(f"[{slot[0].upper()}]{w.name}{ammo_part}")
            else:
                parts.append(f"[{slot[0].upper()}]--")
        return "  ".join(parts)

    def _draw_terminal(self) -> None:
        sw, sh = self.screen.get_width(), self.screen.get_height()
        panel_w, panel_h = 920, 630
        x0 = (sw - panel_w) // 2
        y0 = (sh - panel_h) // 2
        panel = pygame.Surface((panel_w, panel_h), pygame.SRCALPHA)
        panel.fill((10, 12, 18, 235))
        pygame.draw.rect(panel, (90, 100, 120), panel.get_rect(), 1, border_radius=8)
        self.screen.blit(panel, (x0, y0))

        title = self.font.render("Chamber Terminal — TAB switches tab, ESC closes", True, (240, 245, 255))
        self.screen.blit(title, (x0 + 18, y0 + 14))

        # Tab bar
        tab_x = x0 + 18
        tab_y = y0 + 50
        for i, name in enumerate(TAB_NAMES):
            color = (255, 220, 130) if i == self.active_tab else (160, 170, 190)
            txt = self.font_small.render(name, True, color)
            self.screen.blit(txt, (tab_x, tab_y))
            tab_x += txt.get_width() + 24
        pygame.draw.line(self.screen, (60, 70, 90), (x0 + 12, y0 + 78), (x0 + panel_w - 12, y0 + 78), 1)

        content_x = x0 + 24
        content_y = y0 + 92
        if self.active_tab == TAB_LOADOUT:
            self._draw_loadout_tab(content_x, content_y)
        elif self.active_tab == TAB_WEAPON_STASH:
            self._draw_weapon_stash_tab(content_x, content_y)
        elif self.active_tab == TAB_ITEM_STASH:
            self._draw_item_stash_tab(content_x, content_y)
        elif self.active_tab == TAB_AMMO:
            self._draw_ammo_tab(content_x, content_y)
        elif self.active_tab == TAB_UPGRADES:
            self._draw_upgrades_tab(content_x, content_y)

    def _draw_loadout_tab(self, x: int, y: int) -> None:
        intro = "Pick what you take into the world. ENTER/SPACE cycles, LEFT/RIGHT picks slot, X clears."
        self.screen.blit(self.font_small.render(intro, True, (200, 210, 230)), (x, y))
        y += 30
        by_slot = self.player.weapons_by_slot()
        for i, slot in enumerate(SLOT_ORDER):
            w = by_slot.get(slot)
            label = f"[{i+1}] {slot.upper():<10}"
            value = w.name if w else "— empty —"
            color = (255, 235, 140) if i == self._loadout_slot_idx else (220, 225, 240)
            self.screen.blit(self.font.render(f"{label}: {value}", True, color), (x, y))
            # Show stash options for this slot below the line.
            options = [wid for wid in self.save.chamber_weapon_stash if WEAPON_ID_TO_SLOT.get(wid) == slot]
            options.sort()
            opt_text = "  in stash: " + (", ".join(WEAPON_CATALOG[wid].name for wid in options) if options else "(none)")
            self.screen.blit(self.font_small.render(opt_text, True, (160, 175, 200)), (x + 20, y + 28))
            y += 60
        y += 4
        ammo_line = "Loaded ammo: " + ", ".join(
            f"{wid}:{self.player.ammo.get(wid, 0)}" for wid in ["pistol", "shotgun", "smg", "rifle", "sniper"]
        )
        self.screen.blit(self.font_small.render(ammo_line, True, (180, 200, 220)), (x, y))

    def _draw_weapon_stash_tab(self, x: int, y: int) -> None:
        intro = "Permanent weapon stash — ENTER equips the selected weapon to its slot."
        self.screen.blit(self.font_small.render(intro, True, (200, 210, 230)), (x, y))
        y += 30
        weapons = sorted(set(self.save.chamber_weapon_stash))
        if not weapons:
            self.screen.blit(self.font_small.render("(empty)", True, (170, 180, 200)), (x, y))
            return
        equipped_ids = {w.id for w in self.player.weapons}
        for i, wid in enumerate(weapons):
            w = WEAPON_CATALOG.get(wid)
            if not w:
                continue
            color = (255, 235, 140) if i == self._weapon_cursor else (220, 225, 240)
            tag = "  [equipped]" if wid in equipped_ids else ""
            line = f"{w.name:<16}  slot:{w.slot_type:<10}  dmg:{w.damage:<4}{tag}"
            self.screen.blit(self.font_small.render(line, True, color), (x, y))
            y += 22

    def _draw_item_stash_tab(self, x: int, y: int) -> None:
        intro = "Move items: UP=backpack row, DOWN=stash row, LEFT/RIGHT cursor, ENTER move 1, A move all."
        self.screen.blit(self.font_small.render(intro, True, (200, 210, 230)), (x, y))
        y += 28
        self.screen.blit(self.font.render("BACKPACK", True, (255, 220, 160) if not self._stash_mode else (160, 170, 190)), (x, y))
        self._draw_inventory_strip(x, y + 30, self.backpack, cursor=(self._item_cursor if not self._stash_mode else -1))
        bp_rows = math.ceil(len(self.backpack.slots) / 6)
        ys = y + 30 + bp_rows * 22 + 20
        self.screen.blit(self.font.render("CHAMBER STASH (permanent)", True, (160, 220, 255) if self._stash_mode else (160, 170, 190)), (x, ys))
        self._draw_inventory_strip(x, ys + 30, self.stash, cursor=(self._item_cursor if self._stash_mode else -1))

    def _draw_inventory_strip(self, x: int, y: int, inv: Inventory, cursor: int) -> None:
        per_row = 6
        col_w = 148
        row_h = 22
        for i, cell in enumerate(inv.slots):
            col = i % per_row
            row = i // per_row
            cx = x + col * col_w
            cy = y + row * row_h
            color = (255, 235, 140) if i == cursor else (200, 205, 220)
            if not cell:
                text = f"{i:>2}:—"
            else:
                name = _SHORT_ITEM.get(cell[0], cell[0][:8])
                text = f"{i:>2}:{name} x{cell[1]}"
            self.screen.blit(self.font_small.render(text, True, color), (cx, cy))

    def _draw_ammo_tab(self, x: int, y: int) -> None:
        intro = "Top up loaded ammo from the stash. ENTER=top up half mag, A=fill, SHIFT=deposit carried."
        self.screen.blit(self.font_small.render(intro, True, (200, 210, 230)), (x, y))
        y += 30
        ammo_kinds = self._ammo_kinds()
        for i, wid in enumerate(ammo_kinds):
            w = WEAPON_CATALOG[wid]
            stash = int(self.save.chamber_ammo_stash.get(wid, 0))
            carried = int(self.player.ammo.get(wid, 0))
            mult = ammo_carry_multiplier(self.save.chamber_upgrades)
            cap = int(w.ammo_max * 3 * mult)
            color = (255, 235, 140) if i == self._ammo_cursor else (220, 225, 240)
            line = f"{w.name:<14}  carried {carried}/{cap}   stash {stash}"
            self.screen.blit(self.font_small.render(line, True, color), (x, y))
            y += 22

    def _draw_upgrades_tab(self, x: int, y: int) -> None:
        intro = "Upgrades — spend stash resources to permanently improve the Chamber."
        self.screen.blit(self.font_small.render(intro, True, (200, 210, 230)), (x, y))
        y += 30
        for i, key_name in enumerate(UPGRADE_ORDER):
            spec = UPGRADE_DEFINITIONS[key_name]
            lvl = int(self.save.chamber_upgrades.get(key_name, 0))
            color = (255, 235, 140) if i == self._upgrade_cursor else (220, 225, 240)
            line = f"{spec['label']:<22}  lvl {lvl}/{spec['max']}"
            self.screen.blit(self.font.render(line, True, color), (x, y))
            cost = spec["cost_per_level"]
            cost_str = "cost: " + ", ".join(f"{k} x{v}" for k, v in cost.items())  # type: ignore
            self.screen.blit(self.font_small.render(cost_str, True, (160, 175, 200)), (x + 24, y + 28))
            self.screen.blit(self.font_small.render(str(spec["desc"]), True, (170, 190, 200)), (x + 24, y + 48))
            y += 80

    def _draw_toasts(self) -> None:
        if not self._toast:
            return
        y = 56
        for text, _dur in self._toast[-4:]:
            t = self.font_small.render(text, True, (240, 230, 200))
            bg = pygame.Surface((t.get_width() + 16, t.get_height() + 6), pygame.SRCALPHA)
            bg.fill((10, 12, 18, 200))
            x = (self.screen.get_width() - bg.get_width()) // 2
            self.screen.blit(bg, (x, y - 4))
            self.screen.blit(t, (x + 8, y))
            y += bg.get_height() + 4

    def run(self) -> None:
        try:
            while self.running:
                dt = self.clock.tick(120) / 1000.0
                self.handle_events()
                self.update(dt)
                self.draw()
        finally:
            self._stop_ambient()
