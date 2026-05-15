"""
Open-world survival surface: procedural map, loot, distance-based zombies, extraction to Chamber.
"""

from __future__ import annotations

import math
import os
import random
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, List, Optional, Tuple

import pygame

from aiming import draw_aim_line, draw_crosshair, draw_shotgun_spread_cone
from bullet import Bullet
from camera import Camera
from chunk_tilemap import TileChunkCache
from chamber import chamber_spawn_from_surface
from collision import clamp_rect_to_bounds, rects_overlap
from enemy import Enemy, ZombieState, random_zombie_type_for_danger
from inventory import Inventory, ItemId
from lighting_overlay import LightingOverlay
from loot_system import LootPickup, LootRespawnQueue
from map import FLOOR_CRACKED, FLOOR_GRASS
from particles import ParticleSystem
from player import Player
from save_system import SaveGame, apply_death_penalty, apply_safe_return, write_save
from chamber_progression import (
    ammo_carry_multiplier,
    effective_max_health,
    expedition_backpack_slots,
    hunger_drain_multiplier,
    loot_zones_for_minimap,
    radio_zone_ping_budget,
    thirst_drain_multiplier,
    workbench_tier_bonus_steps,
)
from sprite_atlas import SpriteAtlas
from survival_system import SurvivalState
from ui_hud import draw_controls_panel, draw_minimap, draw_outlined_text, draw_supply_legend_dropdown, draw_survival_hud
from weapons import (
    LOOT_ITEM_TO_WEAPON_ID,
    WEAPON_CATALOG,
    WEAPON_ID_TO_AMMO_ITEM,
    weapons_for_ids,
)
from world_manager import danger_from_chamber
from world_runtime_cache import WorldRuntimeData, clone_loot_template

if TYPE_CHECKING:
    from asset_manager import AssetManager
    from sprite_atlas import SpriteAtlas


SCREEN_W = 1280
SCREEN_H = 720
TITLE = "Survival Extraction (Pygame)"
TARGET_FPS = 120

# Open-world ambient (streaming via mixer.music; not in AssetManager SOUND_EXTS).
_SURFACE_MAP_AMBIENT_MP3 = (
    "sounds/723160__newlocknew__ambdsgn_zombieunderground-parkingventilationrumble.mp3"
)

# Combat SFX (assets/sounds/…)
_GUNSHOT_NOVA_WAV = (
    "sounds/608797__novasoundtechnology__nova-cartoon-gunshot-heavy-noise-reduction-"
    "shot-gun-shooting-nova-sound.wav"
)
_KNIFE_HIT_FILE_PREFIX = "573299__samuel"

SHAKE_SHOOT_MAG = 4.0
SHAKE_SHOOT_DUR = 0.07
SHAKE_KILL_MAG = 8.0
SHAKE_KILL_DUR = 0.14

# World → chamber overlap test (must match spawn offset logic below).
SURFACE_DOOR_ENTER_INFLATE = (22, 34)

# Zombie population scales with local threat (HUD %); spawns in a ring around the player.
ZOMBIE_NEAR_RADIUS = 1180
ZOMBIE_SPAWN_MIN_DIST = 240
ZOMBIE_SPAWN_MAX_DIST_BASE = 620
ZOMBIE_SPAWN_MAX_DIST_FAR = 1050
CHAMBER_SAFE_RADIUS = 520
CHAMBER_EXIT_SPAWN_GRACE_S = 18.0


@dataclass
class BloodDecal:
    x: float
    y: float
    radius: int
    alpha: int


class WorldScene:
    @property
    def screen(self) -> pygame.Surface:
        return self._screen_h[0]

    def __init__(
        self,
        screen_holder: List[pygame.Surface],
        clock: pygame.time.Clock,
        project_dir: str,
        save: SaveGame,
        on_enter_chamber: Callable[[SaveGame], None],
        font: pygame.font.Font,
        font_small: pygame.font.Font,
        assets: Optional["AssetManager"] = None,
        toggle_fullscreen: Optional[Callable[[], None]] = None,
        world_data: Optional[WorldRuntimeData] = None,
        atlas: Optional["SpriteAtlas"] = None,
    ) -> None:
        self._screen_h = screen_holder
        self._toggle_fullscreen = toggle_fullscreen
        self.clock = clock
        self.project_dir = project_dir
        self.save = save
        self.on_enter_chamber = on_enter_chamber
        self.font = font
        self.font_small = font_small
        self.assets = assets
        self.closed_to_menu = False
        self.base_dir = project_dir
        self.assets_dir = os.path.join(project_dir, "assets")

        self.atlas = atlas or SpriteAtlas(self.assets_dir, tile_size=32, assets=assets)
        if world_data is None:
            from world_runtime_cache import get_world_runtime

            world_data = get_world_runtime(
                self.atlas,
                int(save.world_seed or 1),
                workbench_tier_bonus_steps(save.chamber_upgrades),
            )
        self.tile_map = world_data.tile_map
        self.chamber_center = world_data.chamber_center
        self.entrance_trigger = world_data.entrance_trigger
        self._loot_interiors = world_data.loot_interiors
        self._car_centers = world_data.car_centers
        self._reachable_mask = world_data.reachable_mask
        self._chunk_cache = TileChunkCache(self.tile_map, self.atlas)
        wpx, wpy = float(save.world_player_x), float(save.world_player_y)
        self._must_clear_door_zone = wpx < 0 or wpy < 0
        if self._must_clear_door_zone:
            tr = self.entrance_trigger
            dz = tr.inflate(*SURFACE_DOOR_ENTER_INFLATE)
            sx = float(tr.centerx)
            rh = Player.HITBOX_H // 2
            # Fully above the auto-enter rect so leaving chamber cannot instant-loop back in.
            sy = float(dz.top) - rh - 52
        else:
            sx, sy = wpx, wpy
        margin = 24
        pw, ph = float(self.tile_map.pixel_width), float(self.tile_map.pixel_height)
        sx = max(margin, min(pw - margin, sx))
        sy = max(margin, min(ph - margin, sy))
        ts = float(self.tile_map.tile_size)
        while self.tile_map.is_solid_tile(int(sx // ts), int(sy // ts)) and sy > ts * 3:
            sy -= 6.0
        self.player = Player(
            sx,
            sy,
            self.assets_dir,
            self.atlas,
            weapons=weapons_for_ids(save.owned_weapon_ids),
        )
        self.player.weapon_index = min(save.weapon_index, len(self.player.weapons) - 1)
        mx_hp = effective_max_health(save.chamber_upgrades)
        self.player.health = min(int(save.health), mx_hp)
        self.player.ammo = dict(save.ammo)

        self.camera = Camera(SCREEN_W, SCREEN_H, smoothing=11.0)
        self.camera.center_on(sx, sy)
        self.bullets: List[Bullet] = []
        self.enemies: List[Enemy] = []
        self.particles = ParticleSystem()
        self.blood_decals: List[BloodDecal] = []
        self.lighting = LightingOverlay(SCREEN_W, SCREEN_H)
        self._damage_flash: float = 0.0
        self._damage_vignette: pygame.Surface = self._build_damage_vignette()
        self.backpack = Inventory.from_list(
            save.backpack, max_slots=expedition_backpack_slots(save.chamber_upgrades)
        )
        self.survival = SurvivalState(hunger=save.hunger, thirst=save.thirst)

        self._wall_rects_cache = world_data.wall_rects_cache
        self._object_block_rects = world_data.object_block_rects
        self._loot_zones = world_data.loot_zones
        self._workbench_tier_bonus = workbench_tier_bonus_steps(save.chamber_upgrades)
        self.loot = clone_loot_template(world_data.loot_template)
        # Independent RNG so respawn timing isn't tied to map seed.
        self._respawn_rng = random.Random()
        self.respawn_queue = LootRespawnQueue.from_list(save.loot_respawn_queue)
        self._world_time_total = float(save.world_time_total)

        self._spawn_credit = 0.0
        self._world_time = float(save.explored_time)
        self._dust_timer = 0.0
        self._footstep_timer = 0.0
        self._gunshot_world: Optional[Tuple[float, float]] = None
        self._gunshot_ttl = 0.0
        self._ambient_part_t = 0.0
        self.running = True
        self._entrance_dwell = 0.0
        # Short settle after spawning at the south door; not needed when resuming mid-map.
        self._entrance_grace = 0.28 if self._must_clear_door_zone else 0.0
        self._spawn_grace_s = (
            CHAMBER_EXIT_SPAWN_GRACE_S if self._must_clear_door_zone else 4.0
        )
        self._sounds = self._load_sounds()
        self._fog_surf = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        # Death summary overlay state — populated in _death().
        self._death_summary: Optional[dict] = None
        self._death_screen_t: float = 0.0
        self._pickup_toasts: List[Tuple[str, float]] = []
        self._supply_legend_open = False
        self._legend_header_rect: Optional[pygame.Rect] = None

        self._start_surface_map_ambient_music()
        self._purge_zombies_in_safe_zone()

    def _start_surface_map_ambient_music(self) -> None:
        """Loop underground / parking ventilation rumble while on the surface map."""
        if not pygame.mixer.get_init():
            return
        path = os.path.join(self.assets_dir, _SURFACE_MAP_AMBIENT_MP3)
        if not os.path.isfile(path):
            return
        try:
            pygame.mixer.music.load(path)
            pygame.mixer.music.set_volume(0.38)
            pygame.mixer.music.play(-1)
        except pygame.error:
            pass

    @staticmethod
    def _stop_surface_map_ambient_music() -> None:
        if not pygame.mixer.get_init():
            return
        try:
            pygame.mixer.music.stop()
        except pygame.error:
            pass

    def _load_sounds(self) -> dict:
        sounds: dict = {}
        mapping = {
            "gunshot": (_GUNSHOT_NOVA_WAV, os.path.basename(_GUNSHOT_NOVA_WAV)),
            "hit": ("sounds/hit.wav", "hit.wav"),
            "explode": ("sounds/explode.wav", "explode.wav"),
            "footstep": ("sounds/footstep.wav", "footstep.wav"),
        }
        for key, (rel, legacy) in mapping.items():
            if self.assets:
                s = self.assets.sound(rel)
                if s is not None:
                    sounds[key] = s
                    continue
            path = os.path.join(self.assets_dir, rel.replace("/", os.sep))
            if os.path.isfile(path):
                try:
                    sounds[key] = pygame.mixer.Sound(path)
                except pygame.error:
                    pass
                continue
            path = os.path.join(self.assets_dir, legacy)
            if os.path.isfile(path):
                try:
                    sounds[key] = pygame.mixer.Sound(path)
                except pygame.error:
                    pass
        # Knife-on-zombie hit: any file in sounds/ whose name starts with Freesound prefix.
        sd = os.path.join(self.assets_dir, "sounds")
        if os.path.isdir(sd):
            for fn in sorted(os.listdir(sd)):
                if not fn.startswith(_KNIFE_HIT_FILE_PREFIX):
                    continue
                low = fn.lower()
                if not low.endswith((".wav", ".ogg", ".mp3")):
                    continue
                kpath = os.path.join(sd, fn)
                try:
                    sounds["knife_hit"] = pygame.mixer.Sound(kpath)
                except pygame.error:
                    continue
                break
        return sounds

    def _play(self, name: str) -> None:
        s = self._sounds.get(name)
        if s:
            s.play()

    def _danger_at(self, wx: float, wy: float) -> float:
        return danger_from_chamber(wx, wy, self.chamber_center)

    def _persist(self) -> None:
        mx_hp = effective_max_health(self.save.chamber_upgrades)
        self.player.health = min(mx_hp, self.player.health)
        wx = float(self.player.rect.centerx)
        wy = float(self.player.rect.centery)
        self.save.world_player_x = wx
        self.save.world_player_y = wy
        self.save.player_x = wx
        self.save.player_y = wy
        self.save.health = int(self.player.health)
        self.save.weapon_index = int(self.player.weapon_index)
        self.save.ammo = dict(self.player.ammo)
        self.save.hunger = float(self.survival.hunger)
        self.save.thirst = float(self.survival.thirst)
        self.save.backpack = self.backpack.to_list()
        self.save.scene = "world"
        self.save.explored_time = float(self._world_time)
        self.save.world_time_total = float(self._world_time_total)
        self.save.loot_respawn_queue = self.respawn_queue.to_list()
        self.save.owned_weapon_ids = [w.id for w in self.player.weapons]
        write_save(self.project_dir, self.save)

    def _complete_enter_chamber(self) -> None:
        self._persist()
        # SAFE RETURN — promote run loot (carried weapons) to permanent stash.
        promotion = apply_safe_return(self.save)
        # Smuggle the promotion summary onto the save object so the Chamber
        # scene can surface it as a toast on its next frame. The attribute is
        # not part of the JSON dataclass so it won't persist past this hop.
        setattr(self.save, "_last_safe_return_promotion", promotion.get("new_weapons", []))
        # Always spawn inside the bunker on surface entry (avoids chamber_player matching
        # world coords in the same numeric range as the small chamber map).
        sx, sy = chamber_spawn_from_surface()
        self.save.chamber_player_x = sx
        self.save.chamber_player_y = sy
        self.save.player_x = sx
        self.save.player_y = sy
        self.save.scene = "chamber"
        write_save(self.project_dir, self.save)
        self.on_enter_chamber(self.save)
        self.running = False

    def _clamp_camera(self) -> None:
        z = self.camera.zoom
        vw = SCREEN_W / z
        vh = SCREEN_H / z
        max_x = max(0, self.tile_map.pixel_width - vw)
        max_y = max(0, self.tile_map.pixel_height - vh)
        self.camera.x = max(0, min(self.camera.x, max_x))
        self.camera.y = max(0, min(self.camera.y, max_y))

    def _mouse_world(self) -> Tuple[int, int]:
        mx, my = pygame.mouse.get_pos()
        wx, wy = self.camera.screen_to_world(float(mx), float(my))
        return int(wx), int(wy)

    def _add_blood(self, x: float, y: float) -> None:
        import random as rnd

        for _ in range(5):
            self.blood_decals.append(
                BloodDecal(
                    x + rnd.uniform(-12, 12),
                    y + rnd.uniform(-12, 12),
                    radius=rnd.randint(4, 11),
                    alpha=rnd.randint(85, 170),
                )
            )
        if len(self.blood_decals) > 420:
            self.blood_decals = self.blood_decals[-320:]

    @staticmethod
    def _zombie_target_for_threat(danger: float) -> int:
        """~0–1 at the door, scaling to ~15 at 100% threat."""
        d = max(0.0, min(1.0, danger))
        if d < 0.08:
            return 0
        if d < 0.18:
            return 1
        if d < 0.30:
            return 2
        return int(2 + 13 * ((d - 0.2) / 0.8) ** 1.08)

    def _count_alive_near(self, px: float, py: float, radius: float) -> int:
        r2 = radius * radius
        n = 0
        for e in self.enemies:
            if e.state != ZombieState.ALIVE:
                continue
            ex = float(e.rect.centerx) - px
            ey = float(e.rect.centery) - py
            if ex * ex + ey * ey <= r2:
                n += 1
        return n

    def _spawn_zombie_at(self, x: float, y: float, d_here: float) -> None:
        dz = self._danger_at(x, y)
        zt = random_zombie_type_for_danger(dz * 0.94 + d_here * 0.06)
        scale = 0.78 + 0.68 * max(dz, d_here)
        self.enemies.append(Enemy(x, y, zt, wave_scale=scale))

    def _purge_zombies_in_safe_zone(self) -> None:
        """Remove living zeds inside the chamber safe bubble (e.g. after exit)."""
        ccx, ccy = self.chamber_center
        r2 = CHAMBER_SAFE_RADIUS * CHAMBER_SAFE_RADIUS
        kept: List[Enemy] = []
        for e in self.enemies:
            if e.state == ZombieState.DEAD:
                kept.append(e)
                continue
            ex = float(e.rect.centerx) - ccx
            ey = float(e.rect.centery) - ccy
            if ex * ex + ey * ey > r2:
                kept.append(e)
        self.enemies = kept

    def _pick_spawn_near_player(self, px: float, py: float, d_here: float) -> Optional[Tuple[float, float]]:
        """Ring around the player so new zeds are actually seen, not on the other side of the map."""
        ts = float(self.tile_map.tile_size)
        pw, ph = float(self.tile_map.pixel_width), float(self.tile_map.pixel_height)
        ccx, ccy = self.chamber_center
        min_d = ZOMBIE_SPAWN_MIN_DIST + 40 * (1.0 - d_here)
        max_d = ZOMBIE_SPAWN_MAX_DIST_BASE + (ZOMBIE_SPAWN_MAX_DIST_FAR - ZOMBIE_SPAWN_MAX_DIST_BASE) * d_here
        if d_here < 0.2:
            max_d = min(max_d, 420.0)
        pad = ts * 2
        for _ in range(40):
            ang = random.uniform(0, math.tau)
            dist = random.uniform(min_d, max_d)
            x = px + math.cos(ang) * dist
            y = py + math.sin(ang) * dist
            if x < pad or y < pad or x > pw - pad or y > ph - pad:
                continue
            col, row = int(x // ts), int(y // ts)
            if self.tile_map.is_solid_tile(col, row):
                continue
            if math.hypot(x - ccx, y - ccy) < CHAMBER_SAFE_RADIUS * 0.92:
                continue
            dz = self._danger_at(x, y)
            if d_here < 0.2 and dz > d_here + 0.08:
                continue
            if dz < 0.04 and random.random() < 0.55:
                continue
            return x, y
        return None

    def _try_spawn(self, dt: float) -> None:
        """Keep nearby zombie count tied to local threat (~0 at door → ~15 at 100%)."""
        if self._spawn_grace_s > 0.0:
            self._spawn_grace_s = max(0.0, self._spawn_grace_s - dt)
            self._purge_zombies_in_safe_zone()
            return

        px = float(self.player.rect.centerx)
        py = float(self.player.rect.centery)
        d_here = self._danger_at(px, py)
        self._purge_zombies_in_safe_zone()
        target = self._zombie_target_for_threat(d_here)
        if target <= 0:
            return
        nearby = self._count_alive_near(px, py, ZOMBIE_NEAR_RADIUS)
        if nearby >= target:
            return

        deficit = target - nearby
        self._spawn_credit += dt * (0.65 + 3.2 * d_here + 0.25 * deficit)
        burst = 1 if deficit <= 2 else min(2, deficit)

        spawned = 0
        while self._spawn_credit >= 1.0 and nearby < target and spawned < burst:
            self._spawn_credit -= 1.0
            pos = self._pick_spawn_near_player(px, py, d_here)
            if pos is None:
                break
            self._spawn_zombie_at(pos[0], pos[1], d_here)
            nearby += 1
            spawned += 1

    @staticmethod
    def _build_damage_vignette() -> pygame.Surface:
        # Non-SRCALPHA surface so set_alpha() works at draw time.
        # Gradient is encoded in the red channel; center is colorkey (transparent).
        surf = pygame.Surface((SCREEN_W, SCREEN_H))
        TRANSPARENT = (0, 0, 0)
        surf.fill(TRANSPARENT)
        surf.set_colorkey(TRANSPARENT)
        border = 110
        for i in range(border, 0, -1):
            t = (i / border) ** 1.4
            red = int(230 * t)
            if red < 4:
                continue  # too close to colorkey, skip
            inset = border - i
            pygame.draw.rect(
                surf, (red, 0, 0),
                pygame.Rect(inset, inset, SCREEN_W - inset * 2, SCREEN_H - inset * 2),
                1,
            )
        return surf

    def _reload_from_backpack(self) -> None:
        w = self.player.weapon
        if not w.uses_ammo:
            self._toast_pickup("Arma melee nu are nevoie de muniție.")
            return
        ammo_item = WEAPON_ID_TO_AMMO_ITEM.get(w.id, "")
        if not ammo_item:
            return
        current = self.player.ammo.get(w.id, 0)
        needed = w.ammo_max - current
        if needed <= 0:
            self._toast_pickup(f"{w.name}: muniție plină ({current}/{w.ammo_max}).")
            return
        available = self.backpack.count_item(ammo_item)
        if available <= 0:
            self._toast_pickup(f"Nu ai {ammo_item} în rucsac.")
            return
        transfer = min(needed, available)
        self.backpack.remove(ammo_item, transfer)
        self.player.ammo[w.id] = current + transfer
        self._toast_pickup(f"Reîncărcat {w.name}: +{transfer} → {current + transfer}/{w.ammo_max}.")

    def _fire_weapon(self, mouse_world: Tuple[int, int]) -> None:
        w = self.player.weapon
        mx, my = mouse_world
        cx, cy = self.player.rect.centerx, self.player.rect.centery
        base = math.atan2(my - cy, mx - cx)
        bx, by = self.player.muzzle_position()
        for _ in range(w.pellets):
            ang = base + random.uniform(-w.spread, w.spread)
            self.bullets.append(
                Bullet(
                    bx,
                    by,
                    ang,
                    damage=w.damage,
                    speed=w.bullet_speed,
                    trail_interval=w.trail_interval,
                    atlas=self.atlas,
                    weapon_id=w.id,
                )
            )
        self.player.register_shot()
        self.particles.muzzle_flash(bx, by, base)
        self.particles.muzzle_smoke(bx, by, base)
        self.particles.shell_casing(bx, by, base)
        flash = 1.3 if w.id == "shotgun" else 1.0
        self.lighting.trigger_muzzle_flash(flash)
        self.camera.add_shake(SHAKE_SHOOT_MAG * (1.1 if w.id == "shotgun" else 1.0), SHAKE_SHOOT_DUR)
        if w.id != "knife":
            self._play("gunshot")
        self._gunshot_world = (bx, by)
        self._gunshot_ttl = 0.42

    def _apply_loot(self, loot: LootPickup) -> None:
        item = loot.item_id
        amt = loot.amount
        # Weapon pickup: add weapon to inventory + a small starter mag of its ammo.
        if item in LOOT_ITEM_TO_WEAPON_ID:
            wid = LOOT_ITEM_TO_WEAPON_ID[item]
            ids = {w.id for w in self.player.weapons}
            ids.add(wid)
            self.player.weapons = weapons_for_ids(ids)
            weapon = WEAPON_CATALOG.get(wid)
            starter = max(4, weapon.ammo_max // 3) if weapon else 8
            self.player.ammo[wid] = self.player.ammo.get(wid, 0) + starter
            wname = weapon.name if weapon else wid
            self._toast_pickup(f"Armă: {wname} (+{starter} muniție încărcată în arma asta)")
            return
        # Consumables / ammo flow into the backpack; ammo overflow tops off the gun.
        overflow = self.backpack.add(str(item), amt)
        in_bp = amt - overflow
        if in_bp > 0:
            self._toast_pickup(f"+{in_bp} {self._item_label_ro(str(item))} → rucsac")
        if overflow > 0 and not str(item).startswith("ammo_"):
            self._toast_pickup(f"Rucsac plin: {overflow}× {self._item_label_ro(str(item))} nu a încăput")
        if overflow > 0 and str(item).startswith("ammo_"):
            wid = str(item).replace("ammo_", "")
            weapon = WEAPON_CATALOG.get(wid)
            mult = ammo_carry_multiplier(self.save.chamber_upgrades)
            cap = int(weapon.ammo_max * 3 * mult) if weapon is not None else 999
            before = self.player.ammo.get(wid, 0)
            self.player.ammo[wid] = min(cap, before + overflow)
            after = self.player.ammo[wid]
            if after > before:
                self._toast_pickup(f"+{after - before} muniție în magazie ({wid}) — vezi cifra sus doar dacă ai arma asta selectată")
            elif overflow > 0:
                self._toast_pickup(
                    "Plafon muniție încărcată / rucsac plin — schimbă arma (1/2/3) sau golește rucsacul"
                )

    def _pickup_loot(self) -> None:
        for loot in self.loot:
            if not loot.alive:
                continue
            if self.player.rect.colliderect(loot.rect.inflate(14, 14)):
                self._apply_loot(loot)
                loot.alive = False
                self.particles.hit_spark(loot.rect.centerx, loot.rect.centery)
                # Schedule a respawn in this zone — randomised position next time.
                self.respawn_queue.schedule(
                    self._respawn_rng,
                    loot.anchor_xy,
                    loot.zone_kind,
                    self._world_time_total,
                )

    def _tick_loot_respawn(self, dt: float) -> None:
        self._world_time_total += dt
        if not self.respawn_queue.pending:
            return
        new_pickups = self.respawn_queue.tick(
            self._respawn_rng,
            self._world_time_total,
            self.chamber_center,
            self.tile_map.pixel_width,
            self.tile_map.pixel_height,
            wall_rects_hint=self._wall_rects_cache,
            existing_loot=[lt for lt in self.loot if lt.alive],
            reachable_mask=self._reachable_mask,
            tile_size=self.tile_map.tile_size,
            object_block_rects=self._object_block_rects,
            workbench_tier_bonus=self._workbench_tier_bonus,
        )
        if new_pickups:
            # Keep the alive list tidy — drop dead pickups occasionally.
            if len(self.loot) > 600:
                self.loot = [lt for lt in self.loot if lt.alive]
            self.loot.extend(new_pickups)

    def _toast_pickup(self, msg: str, duration: float = 2.75) -> None:
        self._pickup_toasts.append((msg, duration))
        if len(self._pickup_toasts) > 6:
            self._pickup_toasts = self._pickup_toasts[-6:]

    @staticmethod
    def _item_label_ro(item_id: str) -> str:
        return {
            "food": "mâncare",
            "water": "apă",
            "medkit": "trusă",
            "weapon_parts": "piese armă",
            "battery": "baterii",
            "scrap": "fier vechi",
            "tech_module": "modul tech",
            "ammo_pistol": "gloanțe pistol",
            "ammo_shotgun": "cartușe shotgun",
            "ammo_smg": "muniție SMG",
            "ammo_rifle": "muniție pușcă",
            "ammo_sniper": "muniție lunetă",
        }.get(item_id, item_id)

    def _backpack_supplies_summary(self) -> str:
        parts: List[str] = []
        for key, short in [
            ("food", "mânc"),
            ("water", "apă"),
            ("medkit", "med"),
            ("weapon_parts", "pies"),
            ("battery", "bat"),
            ("scrap", "scr"),
            ("tech_module", "TEC"),
            ("ammo_pistol", "PT"),
            ("ammo_shotgun", "SG"),
            ("ammo_smg", "SMG"),
            ("ammo_rifle", "RF"),
            ("ammo_sniper", "SN"),
        ]:
            n = self.backpack.count_item(key)
            if n:
                parts.append(f"{short}×{n}")
        return " ".join(parts) if parts else "— gol —"

    def handle_events(self) -> None:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self._persist()
                self.closed_to_menu = True
                self.running = False
            if event.type == pygame.KEYDOWN:
                mods = pygame.key.get_mods()
                if event.key == pygame.K_F11 or (
                    event.key == pygame.K_RETURN and (mods & pygame.KMOD_ALT)
                ):
                    if self._toggle_fullscreen:
                        self._toggle_fullscreen()
                    continue
                if event.key == pygame.K_ESCAPE:
                    self._persist()
                    self.closed_to_menu = True
                    self.running = False
                if event.key in (pygame.K_1, pygame.K_2, pygame.K_3):
                    idx = {pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2}[event.key]
                    self.player.set_weapon_slot(idx)
                if event.key == pygame.K_q:
                    if self.backpack.remove(ItemId.FOOD.value, 1) >= 1:
                        self.survival.eat(36)
                if event.key == pygame.K_r:
                    if self.backpack.remove(ItemId.WATER.value, 1) >= 1:
                        self.survival.drink(40)
                if event.key == pygame.K_f:
                    if self.backpack.remove(ItemId.MEDKIT.value, 1) >= 1:
                        mx = effective_max_health(self.save.chamber_upgrades)
                        self.player.health = min(mx, self.player.health + 36)
                if event.key == pygame.K_x:
                    self._reload_from_backpack()
                if event.key == pygame.K_l:
                    self._supply_legend_open = not self._supply_legend_open
            elif event.type == pygame.MOUSEBUTTONDOWN:
                if (
                    event.button == 1
                    and self._legend_header_rect
                    and self._legend_header_rect.collidepoint(event.pos)
                ):
                    self._supply_legend_open = not self._supply_legend_open

    def _death(self) -> None:
        """First frame HP hits zero: snapshot run loot for the overlay, then wipe run layer on save."""
        self.save.owned_weapon_ids = [w.id for w in self.player.weapons]
        self.save.ammo = dict(self.player.ammo)
        self.save.backpack = self.backpack.to_list()
        lost_weapons = [w.id for w in self.player.weapons if w.id not in self.save.chamber_weapon_stash]
        lost_ammo = sum(int(v) for v in self.player.ammo.values() if v)
        lost_items = self._count_run_loot_items()
        self._death_summary = {
            "weapons": lost_weapons,
            "ammo": int(lost_ammo),
            "items": int(lost_items),
        }
        self._death_screen_t = 3.4  # seconds the summary stays on screen
        apply_death_penalty(self.save)
        write_save(self.project_dir, self.save)

    def _finalize_death(self) -> None:
        self.running = False
        self.on_enter_chamber(self.save)

    def _draw_death_overlay(self) -> None:
        if not getattr(self, "_death_summary", None):
            return
        sw, sh = SCREEN_W, SCREEN_H
        overlay = pygame.Surface((sw, sh), pygame.SRCALPHA)
        overlay.fill((4, 6, 10, 200))
        self.screen.blit(overlay, (0, 0))
        title = self.font.render("YOU DIED", True, (250, 110, 110))
        self.screen.blit(title, (sw // 2 - title.get_width() // 2, sh // 2 - 120))
        summary = self._death_summary
        lines = []
        if summary.get("weapons"):
            from weapons import WEAPON_CATALOG as _WC
            names = ", ".join(_WC[w].name for w in summary["weapons"] if w in _WC) or "—"
            lines.append(f"Lost run weapons: {names}")
        else:
            lines.append("Lost run weapons: —")
        lines.append(f"Lost loaded ammo: {summary.get('ammo', 0)}")
        lines.append(f"Lost backpack items: {summary.get('items', 0)}")
        lines.append("")
        lines.append("Chamber stash, chamber ammo, and upgrades are intact.")
        lines.append("Your backpack was emptied — only what you stored at home is safe.")
        lines.append("Respawning in the Chamber...")
        y = sh // 2 - 60
        for line in lines:
            t = self.font_small.render(line, True, (230, 230, 240))
            self.screen.blit(t, (sw // 2 - t.get_width() // 2, y))
            y += 26

    def update(self, dt: float) -> None:
        self._world_time += dt
        self._pickup_toasts = [(m, t - dt) for m, t in self._pickup_toasts if t - dt > 0]
        self._gunshot_ttl = max(0.0, self._gunshot_ttl - dt)
        keys = pygame.key.get_pressed()

        hm = hunger_drain_multiplier(self.save.chamber_upgrades)
        tm = thirst_drain_multiplier(self.save.chamber_upgrades)
        hp_pen, slow = self.survival.update(dt, in_safe_zone=False, hunger_mult=hm, thirst_mult=tm)
        if hp_pen > 0:
            prev_hp = self.player.health
            self.player.health = max(0, int(self.player.health - hp_pen * dt))
            if self.player.health < prev_hp:
                self._damage_flash = max(self._damage_flash, 0.35)
        self.player.speed_multiplier = max(0.45, 1.0 - slow)

        if self.player.alive:
            self.camera.center_on_smooth(self.player.rect.centerx, self.player.rect.centery, dt)
        self._clamp_camera()
        self.camera.update(dt)
        self.lighting.update(dt)

        mouse_world = self._mouse_world()
        if self.player.alive:
            moving, fx, fy = self.player.update(dt, keys, mouse_world, None, tile_map=self.tile_map)
            m = max(self.player.HITBOX_W, self.player.HITBOX_H) // 2 + 4
            pw, ph = self.tile_map.pixel_width, self.tile_map.pixel_height
            clamp_rect_to_bounds(self.player.rect, m, m, pw - m, ph - m)
            if moving:
                self._dust_timer -= dt
                if self._dust_timer <= 0:
                    fl = self.tile_map.get_floor_at(fx, fy)
                    if fl in (FLOOR_GRASS, FLOOR_CRACKED):
                        self.particles.foot_dust(fx, fy)
                    self._dust_timer = 0.085
                self._footstep_timer -= dt
                if self._footstep_timer <= 0:
                    self._play("footstep")
                    self._footstep_timer = 0.38

        if self.player.alive and pygame.mouse.get_pressed()[0] and self.player.can_shoot():
            self._fire_weapon(mouse_world)

        px, py = float(self.player.rect.centerx), float(self.player.rect.centery)
        danger = self._danger_at(px, py)
        player_danger = min(danger, 0.12) if danger < 0.20 else danger
        ccx, ccy = self.chamber_center
        night = 0.5 + 0.5 * math.sin(self._world_time * 0.012)
        dark = int(72 + 48 * night + danger * 22)
        self.lighting.set_ambient(dark, (12 + int(6 * night), 14 + int(8 * night), 22 + int(10 * night)))

        gs = self._gunshot_world if self._gunshot_ttl > 0 else None
        gt = self._gunshot_ttl

        for e in self.enemies:
            if not e.alive:
                continue
            ex, ey = float(e.rect.centerx), float(e.rect.centery)
            if math.hypot(ex - px, ey - py) > 2400:
                continue
            ed = self._danger_at(ex, ey)
            if player_danger < 0.20:
                if math.hypot(ex - ccx, ey - ccy) < CHAMBER_SAFE_RADIUS:
                    ed = min(ed, 0.05)
            e.update(
                dt,
                self.player.rect,
                self.tile_map,
                None,
                danger=ed * 0.65 + player_danger * 0.35,
                gunshot_world=gs,
                gunshot_ttl=gt,
            )

        for b in self.bullets:
            if b.alive:
                b.update(dt, self.tile_map)

        for b in self.bullets:
            if not b.alive:
                continue
            for e in self.enemies:
                if not e.hittable:
                    continue
                if rects_overlap(b.rect, e.rect):
                    was_alive = e.state == ZombieState.ALIVE
                    e.take_damage(b.damage)
                    e.apply_knockback(b.rect.centerx, b.rect.centery)
                    b.alive = False
                    if b.weapon_id == "knife" and self._sounds.get("knife_hit"):
                        self._play("knife_hit")
                    else:
                        self._play("hit")
                    hx, hy = e.rect.centerx, e.rect.centery
                    if was_alive and e.state == ZombieState.DYING:
                        self.particles.explosion(hx, hy)
                        self.particles.blood_splatter(hx, hy)
                        self._add_blood(hx, hy)
                        self.camera.add_shake(SHAKE_KILL_MAG, SHAKE_KILL_DUR)
                        self._play("explode")
                    elif was_alive:
                        self.particles.blood_hit_wound(hx, hy)
                        self.particles.hit_spark(hx, hy)
                    break

        if self.player.alive:
            self._entrance_grace = max(0.0, self._entrance_grace - dt)
            door_zone = self.entrance_trigger.inflate(*SURFACE_DOOR_ENTER_INFLATE)
            if self._must_clear_door_zone and not self.player.rect.colliderect(door_zone):
                self._must_clear_door_zone = False

            in_zone = self.player.rect.colliderect(door_zone)
            armed = not self._must_clear_door_zone and self._entrance_grace <= 0.0

            if armed and in_zone:
                self._entrance_dwell += dt
                if self._entrance_dwell >= 0.48:
                    self._complete_enter_chamber()
                    return
            else:
                self._entrance_dwell = 0.0

        if self.player.alive:
            for e in self.enemies:
                if e.state != ZombieState.ALIVE:
                    continue
                if rects_overlap(self.player.rect, e.rect):
                    dmg = e.try_contact_damage()
                    if dmg:
                        self.player.take_damage(dmg)
                        self.player.apply_knockback(e.rect.centerx, e.rect.centery)
                        self._damage_flash = max(self._damage_flash, 0.55)

        for b in self.bullets:
            if b.alive and b.should_emit_trail(dt):
                c = b.center
                self.particles.bullet_trail(c.x, c.y, b.vx, b.vy)

        self._damage_flash = max(0.0, self._damage_flash - dt * 1.8)
        self.particles.update(dt)
        self.bullets = [b for b in self.bullets if b.alive]
        self.enemies = [e for e in self.enemies if e.state != ZombieState.DEAD]

        if not self.player.alive:
            if not getattr(self, "_death_summary", None):
                self._death()
            else:
                self._death_screen_t -= dt
                if self._death_screen_t <= 0:
                    self._finalize_death()
            return

        mx_hp = effective_max_health(self.save.chamber_upgrades)
        self.player.health = min(mx_hp, self.player.health)

        self._try_spawn(dt)
        self._pickup_loot()
        self._tick_loot_respawn(dt)

        self._ambient_part_t += dt
        if self._ambient_part_t > 0.08:
            self._ambient_part_t = 0.0
            self.particles.foot_dust(px + random.uniform(-40, 40), py + random.uniform(-40, 40))

    def _draw_fog(self) -> None:
        self._fog_surf.fill((0, 0, 0, 0))
        cx, cy = SCREEN_W // 2, SCREEN_H // 2
        for r in range(8, 0, -1):
            a = 5 + r * 3
            pygame.draw.circle(self._fog_surf, (18, 20, 28, a), (cx, cy), 80 + r * 95, width=0)
        self.screen.blit(self._fog_surf, (0, 0))

    def _draw_blood(self) -> None:
        for d in self.blood_decals:
            sx, sy = self.camera.world_to_screen(d.x, d.y)
            if not (-50 < sx < SCREEN_W + 50 and -50 < sy < SCREEN_H + 50):
                continue
            surf = pygame.Surface((d.radius * 2 + 2, d.radius * 2 + 2), pygame.SRCALPHA)
            pygame.draw.circle(surf, (120, 20, 25, d.alpha), (d.radius + 1, d.radius + 1), d.radius)
            self.screen.blit(surf, (sx - d.radius - 1, sy - d.radius - 1))

    def _draw_aiming_overlay(self) -> None:
        if not self.player.alive:
            return
        cx, cy = self.player.rect.centerx, self.player.rect.centery
        mx, my = self._mouse_world()
        ang = math.atan2(my - cy, mx - cx)
        w = self.player.weapon
        if w.id == "shotgun":
            bx, by = self.player.muzzle_position()
            draw_shotgun_spread_cone(self.screen, self.camera, (bx, by), ang, w.spread)
        draw_aim_line(self.screen, self.camera, (float(cx), float(cy)), (float(mx), float(my)))

    def _draw_ui(self, fps: float) -> None:
        alive_z = sum(1 for e in self.enemies if e.state == ZombieState.ALIVE)
        w = self.player.weapon
        ammo = self.player.ammo.get(w.id, 0) if w.uses_ammo else None
        d = self._danger_at(float(self.player.rect.centerx), float(self.player.rect.centery))
        # Recompute the run-loot view every frame so newly-picked-up weapons
        # show up as warning-tagged immediately.
        self.player.update_run_loot_view(self.save.chamber_weapon_stash)
        run_weapons = sorted(self.player.run_loot_weapons)
        run_items = self._count_run_loot_items()
        mx_hp = effective_max_health(self.save.chamber_upgrades)
        budget = radio_zone_ping_budget(self.save.chamber_upgrades)
        loot_hints = (
            loot_zones_for_minimap(
                self._loot_zones,
                (float(self.player.rect.centerx), float(self.player.rect.centery)),
                budget,
            )
            if budget > 0
            else None
        )
        right_bottom = draw_survival_hud(
            self.screen,
            self.font,
            self.font_small,
            health=self.player.health,
            health_max=mx_hp,
            hunger=self.survival.hunger,
            thirst=self.survival.thirst,
            ammo=(ammo if ammo is not None else 0),
            weapon_name=w.name + ("  (MELEE)" if not w.uses_ammo else ""),
            threat_pct=d * 100.0,
            zombie_count=alive_z,
            fps=fps,
            screen_w=SCREEN_W,
            hint="",
            current_is_run_loot=self.player.current_weapon_is_run_loot(),
            run_loot_weapons=run_weapons,
            run_loot_items=run_items,
            backpack_supplies_summary=self._backpack_supplies_summary(),
        )
        draw_controls_panel(self.screen, self.font_small, screen_h=SCREEN_H)
        self._legend_header_rect = draw_supply_legend_dropdown(
            self.screen,
            self.font_small,
            screen_w=SCREEN_W,
            panel_w=300,
            top_y=right_bottom + 4,
            expanded=self._supply_legend_open,
        )
        draw_minimap(
            self.screen,
            self.camera,
            (float(self.player.rect.centerx), float(self.player.rect.centery)),
            self.chamber_center,
            self.tile_map.pixel_width,
            self.tile_map.pixel_height,
            pygame.Rect(SCREEN_W - 148, SCREEN_H - 148, 132, 132),
            entrance_rect_world=self.entrance_trigger,
            loot_zone_hints=loot_hints,
        )

    def _count_run_loot_items(self) -> int:
        # Everything in the backpack is "run loot" — there's no concept of
        # "carried-but-protected" items mid-run. The HUD uses this count to
        # warn the player about what they'd lose on death.
        n = 0
        for cell in self.backpack.slots:
            if cell:
                n += int(cell[1])
        return n

    def _draw_pickup_toasts(self) -> None:
        if not self._pickup_toasts:
            return
        # Draw centered at top, below the at-risk warning banner (which sits at pad=12).
        line_h = 22
        msgs = self._pickup_toasts[-5:]
        total_h = len(msgs) * line_h
        y = 52  # below the top-center banner area
        for msg, rem in msgs:
            alpha = min(255, int(rem / 0.4 * 255)) if rem < 0.4 else 255
            t = self.font_small.render(msg, True, (255, 248, 210))
            bg = pygame.Surface((t.get_width() + 14, t.get_height() + 4), pygame.SRCALPHA)
            bg.fill((10, 12, 20, int(170 * alpha / 255)))
            bx = (SCREEN_W - bg.get_width()) // 2
            self.screen.blit(bg, (bx, y))
            ts = self.font_small.render(msg, True, (255, 248, 210))
            ts.set_alpha(alpha)
            self.screen.blit(ts, (bx + 7, y + 2))
            y += line_h

    def draw(self, fps: float) -> None:
        self.screen.fill((12, 14, 20))
        self._chunk_cache.draw(self.screen, self.camera)
        self._draw_blood()
        for loot in self.loot:
            loot.draw(self.screen, self.camera, self.atlas)

        layers: List[Tuple[float, int, str, object]] = []
        for obj in self.tile_map.objects:
            layers.append((float(obj.rect.centery), 0, "obj", obj))
        for e in self.enemies:
            if e.state != ZombieState.DEAD:
                layers.append((float(e.rect.centery), 1, "en", e))
        if self.player.alive:
            layers.append((float(self.player.rect.centery), 2, "pl", self.player))
        layers.sort(key=lambda t: (t[0], t[1]))

        for _, __, kind, ref in layers:
            if kind == "obj":
                ref.draw(self.screen, self.camera, self.atlas)
            elif kind == "en":
                ref.draw(self.screen, self.camera, self.atlas)
            else:
                ref.draw(self.screen, self.camera)

        for b in self.bullets:
            b.draw(self.screen, self.camera)
        self.particles.draw(self.screen, self.camera)
        self._draw_fog()
        ps = self.camera.world_to_screen(self.player.rect.centerx, self.player.rect.centery)
        mx, my = self._mouse_world()
        aim = math.atan2(my - self.player.rect.centery, mx - self.player.rect.centerx)
        self.lighting.draw(self.screen, ps, aim_angle=aim, flashlight=True)
        if self._damage_flash > 0.0:
            t = min(1.0, self._damage_flash / 0.55)
            self._damage_vignette.set_alpha(int(t * 220))
            self.screen.blit(self._damage_vignette, (0, 0))
        self._draw_aiming_overlay()
        self._draw_ui(fps)
        self._draw_pickup_toasts()
        if self.player.alive:
            mx2, my2 = pygame.mouse.get_pos()
            draw_crosshair(self.screen, mx2, my2)
        self._draw_death_overlay()
        pygame.display.flip()

    def run(self) -> None:
        try:
            pygame.mouse.set_visible(False)
            while self.running:
                dt = self.clock.tick(TARGET_FPS) / 1000.0
                fps = self.clock.get_fps()
                self.handle_events()
                self.update(dt)
                if self.running:
                    self.draw(fps)
        finally:
            self._stop_surface_map_ambient_music()
            pygame.mouse.set_visible(True)
