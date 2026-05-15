"""
Zombie enemies: multiple types, wander/chase AI, obstacle steering, death animation.
Sprite frames come from SpriteAtlas (see sprite_atlas.py).
"""

from __future__ import annotations

import math
import random
from enum import IntEnum
from typing import TYPE_CHECKING, Iterable, Optional, Tuple

import pygame

from collision import move_and_slide, move_and_slide_world
from render_utils import blit_entity_shadow

if TYPE_CHECKING:
    from map import TileMap


class ZombieType(IntEnum):
    SLOW = 0
    FAST = 1
    TANK = 2


class ZombieState(IntEnum):
    ALIVE = 0
    DYING = 1
    DEAD = 2


class Enemy:
    """Chase player across the map; light wall avoidance."""

    # Chase when the player is within ~1 screen + margin; otherwise wander (less constant swarm)
    DETECT_RANGE = 820.0
    WANDER_SPEED_MUL = 0.58
    CONTACT_DAMAGE = {ZombieType.SLOW: 9, ZombieType.FAST: 7, ZombieType.TANK: 14}
    CONTACT_COOLDOWN = 0.55

    def __init__(self, x: float, y: float, ztype: ZombieType, wave_scale: float = 1.0) -> None:
        self.ztype = ztype
        scale = max(0.75, min(1.45, wave_scale))
        base = {ZombieType.SLOW: 26, ZombieType.FAST: 22, ZombieType.TANK: 34}
        self.BODY = base[ztype]
        self.rect = pygame.Rect(int(x), int(y), self.BODY, self.BODY)
        spd = {ZombieType.SLOW: 78.0, ZombieType.FAST: 158.0, ZombieType.TANK: 52.0}
        self.speed = spd[ztype] * (0.9 + 0.1 * scale)
        hp = {ZombieType.SLOW: 38, ZombieType.FAST: 20, ZombieType.TANK: 95}
        self.max_health = int(hp[ztype] * scale)
        self.health = self.max_health
        self.state = ZombieState.ALIVE
        self._contact_timer = 0.0
        self._knockback = pygame.math.Vector2(0, 0)
        self._anim_t = 0.0
        self._death_t = 0.0
        self._death_duration = 0.5
        # Wander
        self._wander_timer = random.uniform(0.5, 2.0)
        self._wander_target = pygame.math.Vector2(x + random.uniform(-120, 120), y + random.uniform(-120, 120))
        self._hit_flash = 0.0  # seconds — white flash when damaged
        self._attack_anim = 0.0
        self._stuck_timer = 0.0
        self._last_pos = pygame.math.Vector2(x, y)

    @property
    def alive(self) -> bool:
        return self.state != ZombieState.DEAD

    @property
    def hittable(self) -> bool:
        return self.state == ZombieState.ALIVE

    def update(
        self,
        dt: float,
        player_rect: pygame.Rect,
        tile_map: "TileMap",
        wall_rects: Optional[Iterable[pygame.Rect]] = None,
        *,
        danger: float = 0.35,
        gunshot_world: Optional[Tuple[float, float]] = None,
        gunshot_ttl: float = 0.0,
    ) -> None:
        if self._hit_flash > 0:
            self._hit_flash = max(0.0, self._hit_flash - dt)
        if self.state == ZombieState.DEAD:
            return
        if self.state == ZombieState.DYING:
            self._death_t += dt
            if self._death_t >= self._death_duration:
                self.state = ZombieState.DEAD
            return

        self._attack_anim = max(0.0, self._attack_anim - dt)
        self._contact_timer = max(0.0, self._contact_timer - dt)
        self._anim_t += dt * (6.0 if self.ztype == ZombieType.FAST else 4.0)

        px, py = player_rect.centerx, player_rect.centery
        ex, ey = self.rect.centerx, self.rect.centery
        dx, dy = px - ex, py - ey
        dist = math.hypot(dx, dy) or 1.0

        d_clamp = max(0.0, min(1.0, danger))
        detect = self.DETECT_RANGE * (0.38 + 0.62 * d_clamp)
        if gunshot_ttl > 0 and gunshot_world is not None:
            gsx, gsy = gunshot_world
            if math.hypot(ex - gsx, ey - gsy) < 520.0:
                detect *= 1.38

        if dist < detect:
            desired = pygame.math.Vector2(dx / dist, dy / dist)
        else:
            self._wander_timer -= dt
            if self._wander_timer <= 0 or (self._wander_target - pygame.math.Vector2(ex, ey)).length() < 24:
                self._wander_timer = random.uniform(0.8, 2.2)
                jitter = pygame.math.Vector2(random.uniform(-140, 140), random.uniform(-140, 140))
                if d_clamp >= 0.22:
                    # Drift toward player only away from the safe / low-threat band.
                    toward = pygame.math.Vector2(px - ex, py - ey)
                    if toward.length_squared() > 1:
                        toward = toward.normalize() * random.uniform(80, 220)
                    self._wander_target = pygame.math.Vector2(ex, ey) + toward * 0.55 + jitter
                else:
                    self._wander_target = pygame.math.Vector2(ex, ey) + jitter
            wx, wy = self._wander_target.x - ex, self._wander_target.y - ey
            wlen = math.hypot(wx, wy) or 1.0
            desired = pygame.math.Vector2(wx / wlen, wy / wlen) * self.WANDER_SPEED_MUL

        desired = self._steer_avoid(desired, tile_map)

        agg = 0.82 + 0.28 * d_clamp
        vel = desired * self.speed * agg * dt
        vel += self._knockback * dt
        self._knockback *= max(0.0, 1.0 - 7.0 * dt)
        if wall_rects is not None:
            move_and_slide(self.rect, vel, wall_rects)
        else:
            move_and_slide_world(self.rect, vel, tile_map)

        # Stuck detection: if barely moved in 0.7s, force a new random wander target.
        cur_pos = pygame.math.Vector2(self.rect.centerx, self.rect.centery)
        if (cur_pos - self._last_pos).length_squared() < 4.0:
            self._stuck_timer += dt
            if self._stuck_timer >= 0.7:
                self._stuck_timer = 0.0
                angle = random.uniform(0, math.tau)
                self._wander_target = cur_pos + pygame.math.Vector2(
                    math.cos(angle) * 160, math.sin(angle) * 160
                )
                self._wander_timer = random.uniform(0.5, 1.2)
        else:
            self._stuck_timer = 0.0
        self._last_pos = cur_pos

    def _steer_avoid(self, desired: pygame.math.Vector2, tile_map: "TileMap") -> pygame.math.Vector2:
        """Try progressively wider angles until a clear direction is found."""
        if desired.length_squared() < 1e-6:
            return desired
        ts = tile_map.tile_size
        cx, cy = self.rect.centerx, self.rect.centery
        base_ang = math.atan2(desired.y, desired.x)
        probe = ts * 1.3
        for delta in (0.0, -0.52, 0.52, -1.05, 1.05, -1.57, 1.57, -2.2, 2.2):
            ang = base_ang + delta
            fx = cx + math.cos(ang) * probe
            fy = cy + math.sin(ang) * probe
            if not tile_map.is_solid_tile(int(fx // ts), int(fy // ts)):
                return pygame.math.Vector2(math.cos(ang), math.sin(ang)) * desired.length()
        # All directions blocked — add small random nudge to escape corners.
        ang = base_ang + random.uniform(-math.pi, math.pi)
        return pygame.math.Vector2(math.cos(ang), math.sin(ang)) * desired.length() * 0.5

    def apply_knockback(self, from_x: float, from_y: float, strength: float = 380.0) -> None:
        if not self.hittable:
            return
        ex, ey = self.rect.centerx, self.rect.centery
        dx, dy = ex - from_x, ey - from_y
        d = math.hypot(dx, dy) or 1.0
        self._knockback.x += (dx / d) * strength
        self._knockback.y += (dy / d) * strength

    def take_damage(self, amount: int) -> None:
        if not self.hittable:
            return
        self._hit_flash = 0.11
        self.health -= amount
        if self.health <= 0:
            self.state = ZombieState.DYING
            self._death_t = 0.0

    def try_contact_damage(self) -> int:
        if self.state != ZombieState.ALIVE:
            return 0
        if self._contact_timer <= 0:
            self._contact_timer = self.CONTACT_COOLDOWN
            self._attack_anim = 0.18
            return self.CONTACT_DAMAGE[self.ztype]
        return 0

    def anim_frame(self) -> int:
        if self.state == ZombieState.DYING:
            i = int((self._death_t / self._death_duration) * 4)
            return min(3, max(0, i))
        return int(self._anim_t) % 4

    def draw(self, surface: pygame.Surface, camera, atlas) -> None:
        if self.state == ZombieState.DEAD:
            return
        cx, cy = self.rect.centerx, self.rect.centery
        sx, sy = camera.world_to_screen(cx, cy)
        dying = self.state == ZombieState.DYING
        blit_entity_shadow(surface, camera, float(cx), float(cy), width=self.BODY + 4, height=12, alpha=68)
        if atlas:
            spr = atlas.zombie_sprite(int(self.ztype), self.anim_frame(), dying)
            ang_deg = 0.0
            if self._attack_anim > 0 and not dying:
                ang_deg = math.sin(self._attack_anim * 40.0) * 6.0
            rotated = pygame.transform.rotate(spr, ang_deg)
            r = rotated.get_rect(center=(sx, sy))
            surface.blit(rotated, r.topleft)
            if self._hit_flash > 0 and not dying:
                t = min(1.0, self._hit_flash / 0.11)
                flash = pygame.Surface(rotated.get_size(), pygame.SRCALPHA)
                flash.fill((255, 255, 255, int(130 * t)))
                surface.blit(flash, r.topleft, special_flags=pygame.BLEND_RGBA_ADD)
        else:
            r = pygame.Rect(sx - self.BODY // 2, sy - self.BODY // 2, self.BODY, self.BODY)
            col = (160, 70, 65) if self.ztype != ZombieType.TANK else (120, 85, 80)
            pygame.draw.ellipse(surface, col, r)
            pygame.draw.circle(surface, (40, 20, 22), (sx - 4, sy - 4), 2)
            pygame.draw.circle(surface, (40, 20, 22), (sx + 4, sy - 4), 2)
            if self._hit_flash > 0 and not dying:
                t = min(1.0, self._hit_flash / 0.11)
                flash = pygame.Surface(r.size, pygame.SRCALPHA)
                flash.fill((255, 255, 255, int(100 * t)))
                surface.blit(flash, r.topleft, special_flags=pygame.BLEND_RGBA_ADD)


def random_zombie_type(wave: int) -> ZombieType:
    """Legacy wave-based weights (arena mode)."""
    return random_zombie_type_for_danger(max(0.0, min(1.0, wave * 0.08)))


def random_zombie_type_for_danger(danger: float) -> ZombieType:
    """0 = mostly slow near safe zone; 1 = more tanks far away."""
    d = max(0.0, min(1.0, danger))
    r = random.random() + d * 0.55
    if r < 0.52 - d * 0.12:
        return ZombieType.SLOW
    if r < 0.82 - d * 0.05:
        return ZombieType.FAST
    return ZombieType.TANK


def spawn_position_outside_view(
    camera_x: float,
    camera_y: float,
    screen_w: int,
    screen_h: int,
    map_w: int,
    map_h: int,
    margin: int = 48,
) -> Tuple[float, float]:
    """Random world position outside the current view but inside the map (with margin)."""
    cx = camera_x + screen_w * 0.5
    cy = camera_y + screen_h * 0.5
    radius = max(screen_w, screen_h) * 0.5 + margin
    pad = 32
    for _ in range(80):
        ang = random.uniform(0, math.tau)
        dist = radius + random.uniform(0, 95)
        x = cx + math.cos(ang) * dist
        y = cy + math.sin(ang) * dist
        x = max(pad, min(map_w - pad, x))
        y = max(pad, min(map_h - pad, y))
        in_view = (
            camera_x + pad <= x <= camera_x + screen_w - pad
            and camera_y + pad <= y <= camera_y + screen_h - pad
        )
        if not in_view:
            return x, y
    return pad + random.random() * (map_w - 2 * pad), pad
