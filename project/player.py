"""
Player: WASD, mouse aim, weapon loadout + ammo, recoil, walk animation frames.

Loadout discipline
------------------
The player carries up to 3 weapons — one per slot (primary / secondary /
melee). The 1 / 2 / 3 number keys map to those slots in order. Slots that
the player hasn't filled are skipped automatically so the index is always
valid.

`run_loot_weapons` is a runtime-only view: every equipped weapon whose id
is NOT present in the chamber's permanent stash is "run loot" and will be
LOST on death until the player makes it home alive (which promotes it to
the permanent stash via save_system.apply_safe_return).
"""

from __future__ import annotations

import math
import os
import random
from typing import TYPE_CHECKING, Iterable, List, Optional, Set, Tuple

import pygame

from collision import move_and_slide, move_and_slide_world
from render_utils import blit_entity_shadow
from weapons import (
    SLOT_MELEE,
    SLOT_ORDER,
    SLOT_PRIMARY,
    SLOT_SECONDARY,
    Weapon,
    survival_starter_weapons,
    weapons_for_ids,
)

if TYPE_CHECKING:
    from map import TileMap
    from sprite_atlas import SpriteAtlas


class Player:
    MOVE_SPEED = 220.0
    MAX_HEALTH = 100
    BODY_W, BODY_H = 40, 40
    HITBOX_W, HITBOX_H = 22, 22

    def __init__(
        self,
        x: float,
        y: float,
        assets_dir: str,
        atlas: Optional["SpriteAtlas"] = None,
        weapons: Optional[List[Weapon]] = None,
    ) -> None:
        self.rect = pygame.Rect(0, 0, self.HITBOX_W, self.HITBOX_H)
        self.rect.center = (int(x), int(y))
        self.health = self.MAX_HEALTH
        self.angle = 0.0
        self.visual_angle = 0.0
        self._knockback = pygame.math.Vector2(0, 0)
        self._shoot_kick = pygame.math.Vector2(0, 0)
        self._recoil = 0.0
        self._anim_t = 0.0
        self._dust_timer = 0.0
        self.speed_multiplier = 1.0

        self.weapons: List[Weapon] = weapons if weapons is not None else survival_starter_weapons()
        self.weapon_index = 0
        self.ammo: dict = {w.id: (w.ammo_max if w.uses_ammo else 0) for w in self.weapons}
        self._fire_cd = 0.0

        # Weapons that are NOT (yet) in the permanent Chamber stash. Used for
        # HUD warnings ("run loot — lost on death"). Set externally by the
        # WorldScene each frame; default empty so chamber/menu screens are
        # unaffected.
        self.run_loot_weapons: Set[str] = set()

        self.assets_dir = assets_dir
        self.atlas = atlas
        self._legacy_sprite: Optional[pygame.Surface] = self._try_load_legacy(assets_dir)

    @staticmethod
    def _try_load_legacy(assets_dir: str) -> Optional[pygame.Surface]:
        path = os.path.join(assets_dir, "player.png")
        if os.path.isfile(path):
            try:
                img = pygame.image.load(path).convert_alpha()
                return pygame.transform.smoothscale(img, (Player.BODY_W + 8, Player.BODY_H + 8))
            except pygame.error:
                return None
        return None

    # ---------------------------------------------------------------------
    # Weapon / loadout
    # ---------------------------------------------------------------------
    @property
    def weapon(self) -> Weapon:
        return self.weapons[self.weapon_index]

    def cycle_weapon(self, delta: int) -> None:
        if not self.weapons:
            return
        self.weapon_index = (self.weapon_index + delta) % len(self.weapons)

    def set_weapon_slot(self, slot_idx: int) -> None:
        """
        Map 0/1/2 → primary / secondary / melee, skipping unowned slots.
        If the requested slot has no weapon, the call is a no-op so the player
        doesn't accidentally swap into nothing.
        """
        if not self.weapons:
            return
        if 0 <= slot_idx < len(SLOT_ORDER):
            target_slot = SLOT_ORDER[slot_idx]
            for i, w in enumerate(self.weapons):
                if w.slot_type == target_slot:
                    self.weapon_index = i
                    return
        # Fallback to direct index for legacy callers / tests.
        if 0 <= slot_idx < len(self.weapons):
            self.weapon_index = slot_idx

    def equip_weapons_by_ids(self, ids: Iterable[str]) -> None:
        """Replace the entire loadout from a list of ids (canonical order)."""
        self.weapons = weapons_for_ids(ids)
        # Preserve weapon_index where possible.
        self.weapon_index = min(self.weapon_index, max(0, len(self.weapons) - 1))
        # Make sure ammo dict has entries for any new weapon ids (0 if none).
        for w in self.weapons:
            self.ammo.setdefault(w.id, 0)

    def update_run_loot_view(self, permanent_weapon_ids: Iterable[str]) -> None:
        """Recompute which equipped weapons are 'run loot' (not yet stored)."""
        perm = set(permanent_weapon_ids)
        self.run_loot_weapons = {w.id for w in self.weapons if w.id not in perm}

    def current_weapon_is_run_loot(self) -> bool:
        return self.weapon.id in self.run_loot_weapons

    def weapons_by_slot(self) -> dict:
        out = {SLOT_PRIMARY: None, SLOT_SECONDARY: None, SLOT_MELEE: None}
        for w in self.weapons:
            if out.get(w.slot_type) is None:
                out[w.slot_type] = w
        return out

    # ---------------------------------------------------------------------
    # Movement / combat tick
    # ---------------------------------------------------------------------
    def update(
        self,
        dt: float,
        keys: pygame.key.ScancodeWrapper,
        mouse_world: Tuple[int, int],
        wall_rects: Optional[Iterable[pygame.Rect]],
        tile_map: Optional["TileMap"] = None,
    ) -> Tuple[bool, float, float]:
        self._fire_cd = max(0.0, self._fire_cd - dt)
        self._recoil *= max(0.0, 1.0 - 14.0 * dt)
        self.visual_angle = self.angle + self._recoil

        dx = float(keys[pygame.K_d] - keys[pygame.K_a])
        dy = float(keys[pygame.K_s] - keys[pygame.K_w])
        vel = pygame.math.Vector2(dx, dy)
        moving = vel.length_squared() > 0
        if moving:
            vel.normalize_ip()
            vel *= self.MOVE_SPEED * self.speed_multiplier * dt
            self._anim_t += dt * 10.0
        else:
            self._anim_t = 0.0

        vel += self._knockback * dt
        self._knockback *= max(0.0, 1.0 - 9.0 * dt)
        vel += self._shoot_kick * dt
        self._shoot_kick *= max(0.0, 1.0 - 18.0 * dt)
        if vel.length_squared() > 0:
            if tile_map is not None:
                move_and_slide_world(self.rect, vel, tile_map)
            elif wall_rects is not None:
                move_and_slide(self.rect, vel, wall_rects)

        mwx, mwy = mouse_world
        cx, cy = self.rect.centerx, self.rect.centery
        self.angle = math.atan2(mwy - cy, mwx - cx)

        foot_x = cx - math.sin(self.angle) * 12
        foot_y = cy + math.cos(self.angle) * 12
        return moving, foot_x, foot_y

    def can_shoot(self) -> bool:
        w = self.weapon
        if not w.uses_ammo:
            return self._fire_cd <= 0  # melee never blocks on ammo
        return self._fire_cd <= 0 and self.ammo.get(w.id, 0) > 0

    def register_shot(self) -> None:
        w = self.weapon
        self._fire_cd = w.fire_rate
        if w.uses_ammo:
            self.ammo[w.id] = max(0, self.ammo.get(w.id, 0) - 1)
        self._recoil += w.recoil * random.uniform(0.85, 1.15)
        # Kick scale per weapon family (melee = soft thrust forward, not backward).
        kick_scale = {
            "pistol": 95.0,
            "shotgun": 165.0,
            "rifle": 75.0,
            "smg": 60.0,
            "sniper": 195.0,
            "knife": -55.0,  # negative = forward lunge
        }.get(w.id, 90.0)
        ca, sa = math.cos(self.angle), math.sin(self.angle)
        self._shoot_kick.x -= ca * kick_scale
        self._shoot_kick.y -= sa * kick_scale

    def muzzle_position(self) -> Tuple[float, float]:
        cx, cy = self.rect.centerx, self.rect.centery
        a = self.visual_angle
        dist = 18.0 if self.weapon.slot_type == SLOT_MELEE else 24.0
        return cx + math.cos(a) * dist, cy + math.sin(a) * dist

    def take_damage(self, amount: int) -> None:
        self.health = max(0, self.health - amount)

    def apply_knockback(self, from_x: float, from_y: float, strength: float = 420.0) -> None:
        cx, cy = self.rect.centerx, self.rect.centery
        dx, dy = cx - from_x, cy - from_y
        d = math.hypot(dx, dy) or 1.0
        self._knockback.x += (dx / d) * strength
        self._knockback.y += (dy / d) * strength

    @property
    def alive(self) -> bool:
        return self.health > 0

    def walk_frame(self) -> int:
        return int(self._anim_t) % 4

    def draw(self, surface: pygame.Surface, camera) -> None:
        cx, cy = self.rect.centerx, self.rect.centery
        sx, sy = camera.world_to_screen(cx, cy)
        ang_deg = -math.degrees(self.visual_angle)

        blit_entity_shadow(surface, camera, float(cx), float(cy))

        if self.atlas:
            spr = self.atlas.player_sprite(self.walk_frame())
            rotated = pygame.transform.rotate(spr, ang_deg)
            r = rotated.get_rect(center=(sx, sy))
            surface.blit(rotated, r.topleft)
        elif self._legacy_sprite:
            rotated = pygame.transform.rotate(self._legacy_sprite, ang_deg)
            r = rotated.get_rect(center=(sx, sy))
            surface.blit(rotated, r.topleft)
        else:
            body = pygame.Surface((self.BODY_W + 4, self.BODY_H + 4), pygame.SRCALPHA)
            pygame.draw.ellipse(body, (70, 140, 220), body.get_rect().inflate(-2, -2))
            pygame.draw.rect(
                body,
                (220, 220, 255),
                (self.BODY_W // 2 + 4, self.BODY_H // 2 - 3, 18, 6),
                border_radius=2,
            )
            rotated = pygame.transform.rotate(body, ang_deg)
            r = rotated.get_rect(center=(sx, sy))
            surface.blit(rotated, r.topleft)
