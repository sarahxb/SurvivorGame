"""
Main game loop: input, update, collisions, layered rendering, weapons, lighting, UI.
Extends the original prototype with sprite atlas, zombies, aim overlay, and smooth camera.
"""

from __future__ import annotations

import math
import os
import random
from dataclasses import dataclass
from typing import List, Tuple

import pygame

from aiming import draw_aim_line, draw_crosshair, draw_shotgun_spread_cone
from asset_manager import AssetManager
from bullet import Bullet
from camera import Camera
from collision import rects_overlap
from enemy import Enemy, ZombieState, random_zombie_type, spawn_position_outside_view
from lighting_overlay import LightingOverlay
from map import FLOOR_CRACKED, FLOOR_GRASS, default_arena_map
from particles import ParticleSystem
from player import Player
from sprite_atlas import SpriteAtlas

# Display / timing
SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720
TITLE = "Survival Extraction (Pygame)"
TARGET_FPS = 144

# Gameplay tuning — moderate pressure (tuned down from “horde” mode)
MAX_ENEMIES = 38
SPAWN_BASE_INTERVAL = 1.55
SHAKE_SHOOT_MAG = 4.0
SHAKE_SHOOT_DUR = 0.07
SHAKE_KILL_MAG = 8.0
SHAKE_KILL_DUR = 0.14

_GUNSHOT_NOVA_WAV = (
    "sounds/608797__novasoundtechnology__nova-cartoon-gunshot-heavy-noise-reduction-"
    "shot-gun-shooting-nova-sound.wav"
)
_KNIFE_HIT_FILE_PREFIX = "573299__samuel"


@dataclass
class BloodDecal:
    x: float
    y: float
    radius: int
    alpha: int


class Game:
    def __init__(self) -> None:
        pygame.init()
        pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
        self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        pygame.mouse.set_visible(False)
        pygame.display.set_caption(TITLE)
        self.clock = pygame.time.Clock()
        self.font = pygame.font.Font(None, 28)
        self.font_small = pygame.font.Font(None, 22)

        self.base_dir = os.path.dirname(os.path.abspath(__file__))
        self.assets_dir = os.path.join(self.base_dir, "assets")
        self.assets = AssetManager(self.assets_dir)

        self.atlas = SpriteAtlas(self.assets_dir, tile_size=32, assets=self.assets)
        self.tile_map = default_arena_map(self.atlas)
        self.camera = Camera(SCREEN_WIDTH, SCREEN_HEIGHT, smoothing=11.0)
        self.player = Player(
            self.tile_map.pixel_width / 2,
            self.tile_map.pixel_height / 2,
            self.assets_dir,
            self.atlas,
        )
        self.bullets: List[Bullet] = []
        self.enemies: List[Enemy] = []
        self.particles = ParticleSystem()
        self.blood_decals: List[BloodDecal] = []
        self.lighting = LightingOverlay(SCREEN_WIDTH, SCREEN_HEIGHT)

        self._spawn_timer = 0.0
        self._wave = 1
        self._kills_this_wave = 0
        self._kills_for_next_wave = 12
        self.running = True
        self._sounds = self._load_sounds()
        self._start_background_music()
        self._dust_timer = 0.0
        self._spawn_starting_zombies()

    def _spawn_starting_zombies(self) -> None:
        """A few starters so the map isn’t empty; not a full ring."""
        px, py = float(self.player.rect.centerx), float(self.player.rect.centery)
        mw, mh = self.tile_map.pixel_width, self.tile_map.pixel_height
        pad = 48
        for i in range(3):
            ang = (math.tau / 3) * i + random.uniform(-0.25, 0.25)
            dist = random.uniform(320, 560)
            x = px + math.cos(ang) * dist
            y = py + math.sin(ang) * dist
            x = max(pad, min(mw - pad, x))
            y = max(pad, min(mh - pad, y))
            self.enemies.append(
                Enemy(x, y, random_zombie_type(1), wave_scale=1.0),
            )

    def _load_sounds(self) -> dict:
        sounds = {}
        mapping = {
            "gunshot": (_GUNSHOT_NOVA_WAV, os.path.basename(_GUNSHOT_NOVA_WAV)),
            "hit": ("sounds/hit.wav", "hit.wav"),
            "explode": ("sounds/explode.wav", "explode.wav"),
        }
        for key, (rel, legacy) in mapping.items():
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

    def _start_background_music(self) -> None:
        """Load and loop background music from assets/sounds/music.ogg (or .mp3)."""
        for filename in ("sounds/music.ogg", "sounds/music.mp3", "music.ogg", "music.mp3"):
            path = os.path.join(self.assets_dir, filename)
            if os.path.isfile(path):
                try:
                    pygame.mixer.music.load(path)
                    pygame.mixer.music.set_volume(0.4)  # 0.0 to 1.0 — adjust to taste
                    pygame.mixer.music.play(-1)          # -1 = loop forever
                except pygame.error:
                    pass
                return

    def _play(self, name: str) -> None:
        s = self._sounds.get(name)
        if s:
            s.play()

    def _clamp_camera_to_map(self) -> None:
        z = self.camera.zoom
        vw = SCREEN_WIDTH / z
        vh = SCREEN_HEIGHT / z
        max_x = max(0, self.tile_map.pixel_width - vw)
        max_y = max(0, self.tile_map.pixel_height - vh)
        self.camera.x = max(0, min(self.camera.x, max_x))
        self.camera.y = max(0, min(self.camera.y, max_y))

    def _mouse_world(self) -> Tuple[int, int]:
        mx, my = pygame.mouse.get_pos()
        wx, wy = self.camera.screen_to_world(float(mx), float(my))
        return int(wx), int(wy)

    def _add_blood(self, x: float, y: float) -> None:
        for _ in range(5):
            self.blood_decals.append(
                BloodDecal(
                    x + random.uniform(-12, 12),
                    y + random.uniform(-12, 12),
                    radius=random.randint(4, 11),
                    alpha=random.randint(85, 170),
                )
            )
        if len(self.blood_decals) > 420:
            self.blood_decals = self.blood_decals[-320:]

    def handle_events(self) -> None:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.running = False
                if event.key == pygame.K_1:
                    self.player.set_weapon_slot(0)
                if event.key == pygame.K_2:
                    self.player.set_weapon_slot(1)
                if event.key == pygame.K_3:
                    self.player.set_weapon_slot(2)

    def _try_spawn(self, dt: float) -> None:
        self._spawn_timer -= dt
        if self._spawn_timer > 0:
            return
        wave_scale = 1.0 + (self._wave - 1) * 0.12
        interval = max(0.55, SPAWN_BASE_INTERVAL - self._wave * 0.06)
        self._spawn_timer = interval * (0.88 + 0.28 * random.random())

        alive_count = sum(1 for e in self.enemies if e.state == ZombieState.ALIVE)
        if alive_count >= MAX_ENEMIES:
            return

        num_spawn = 2 if random.random() < 0.12 and alive_count < MAX_ENEMIES - 3 else 1
        for _ in range(num_spawn):
            if sum(1 for e in self.enemies if e.state == ZombieState.ALIVE) >= MAX_ENEMIES:
                break
            x, y = spawn_position_outside_view(
                self.camera.x,
                self.camera.y,
                SCREEN_WIDTH,
                SCREEN_HEIGHT,
                self.tile_map.pixel_width,
                self.tile_map.pixel_height,
            )
            zt = random_zombie_type(self._wave)
            self.enemies.append(Enemy(x, y, zt, wave_scale=wave_scale))

    def _advance_wave(self) -> None:
        self._wave += 1
        self._kills_this_wave = 0
        self._kills_for_next_wave = 10 + self._wave * 4
        wave_scale = 1.0 + (self._wave - 1) * 0.12
        burst = min(4 + self._wave, 11)
        for _ in range(burst):
            x, y = spawn_position_outside_view(
                self.camera.x,
                self.camera.y,
                SCREEN_WIDTH,
                SCREEN_HEIGHT,
                self.tile_map.pixel_width,
                self.tile_map.pixel_height,
            )
            zt = random_zombie_type(self._wave)
            self.enemies.append(Enemy(x, y, zt, wave_scale=wave_scale))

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

    def update(self, dt: float) -> None:
        keys = pygame.key.get_pressed()
        walls = self.tile_map.get_wall_rects()

        if self.player.alive:
            self.camera.center_on_smooth(self.player.rect.centerx, self.player.rect.centery, dt)
        self._clamp_camera_to_map()
        self.camera.update(dt)
        self.lighting.update(dt)

        mouse_world = self._mouse_world()
        if self.player.alive:
            moving, fx, fy = self.player.update(dt, keys, mouse_world, walls)
            if moving:
                self._dust_timer -= dt
                if self._dust_timer <= 0:
                    fl = self.tile_map.get_floor_at(fx, fy)
                    if fl in (FLOOR_GRASS, FLOOR_CRACKED):
                        self.particles.foot_dust(fx, fy)
                    self._dust_timer = 0.085

        if self.player.alive and pygame.mouse.get_pressed()[0] and self.player.can_shoot():
            self._fire_weapon(mouse_world)

        for e in self.enemies:
            if e.alive:
                e.update(dt, self.player.rect, self.tile_map, walls)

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
                        self._kills_this_wave += 1
                        if self._kills_this_wave >= self._kills_for_next_wave:
                            self._advance_wave()
                    elif was_alive:
                        self.particles.blood_hit_wound(hx, hy)
                        self.particles.hit_spark(hx, hy)
                    break

        if self.player.alive:
            for e in self.enemies:
                if e.state != ZombieState.ALIVE:
                    continue
                if rects_overlap(self.player.rect, e.rect):
                    dmg = e.try_contact_damage()
                    if dmg:
                        self.player.take_damage(dmg)
                        self.player.apply_knockback(e.rect.centerx, e.rect.centery)

        for b in self.bullets:
            if b.alive and b.should_emit_trail(dt):
                c = b.center
                self.particles.bullet_trail(c.x, c.y, b.vx, b.vy)

        self.particles.update(dt)
        self.bullets = [b for b in self.bullets if b.alive]
        self.enemies = [e for e in self.enemies if e.state != ZombieState.DEAD]

        self._try_spawn(dt)

    def _draw_blood(self) -> None:
        for d in self.blood_decals:
            sx, sy = self.camera.world_to_screen(d.x, d.y)
            if not (-50 < sx < SCREEN_WIDTH + 50 and -50 < sy < SCREEN_HEIGHT + 50):
                continue
            surf = pygame.Surface((d.radius * 2 + 2, d.radius * 2 + 2), pygame.SRCALPHA)
            pygame.draw.circle(surf, (120, 20, 25, d.alpha), (d.radius + 1, d.radius + 1), d.radius)
            self.screen.blit(surf, (sx - d.radius - 1, sy - d.radius - 1))

    def _draw_aiming_overlay(self) -> None:
        """Gradient line to cursor; shotgun only — faint spread cone from muzzle."""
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
        ammo = self.player.ammo.get(w.id, 0)
        lines = [
            f"Health: {self.player.health}",
            f"Ammo: {ammo}",
            f"Weapon: {w.name}  [1/2/3]",
            f"Zombies: {alive_z}",
            f"Wave: {self._wave}  ({self._kills_this_wave}/{self._kills_for_next_wave})",
            f"FPS: {fps:.0f}",
        ]
        y = 8
        for line in lines:
            shadow = self.font.render(line, True, (0, 0, 0))
            text = self.font.render(line, True, (235, 240, 255))
            self.screen.blit(shadow, (11, y + 2))
            self.screen.blit(text, (10, y))
            y += 26
        if not self.player.alive:
            msg = "You died — ESC to quit"
            t = self.font.render(msg, True, (255, 90, 90))
            self.screen.blit(t, (SCREEN_WIDTH // 2 - t.get_width() // 2, SCREEN_HEIGHT // 2))

    def draw(self, fps: float) -> None:
        self.screen.fill((12, 14, 20))

        self.tile_map.draw(self.screen, self.camera)
        self._draw_blood()

        if self.player.alive:
            self.player.draw(self.screen, self.camera)
        for e in self.enemies:
            e.draw(self.screen, self.camera, self.atlas)
        for b in self.bullets:
            b.draw(self.screen, self.camera)

        self.particles.draw(self.screen, self.camera)

        ps = self.camera.world_to_screen(self.player.rect.centerx, self.player.rect.centery)
        mxw, myw = self._mouse_world()
        aim = math.atan2(myw - self.player.rect.centery, mxw - self.player.rect.centerx)
        self.lighting.draw(self.screen, ps, aim_angle=aim, flashlight=True)

        self._draw_aiming_overlay()

        self._draw_ui(fps)

        if self.player.alive:
            mx, my = pygame.mouse.get_pos()
            draw_crosshair(self.screen, mx, my)

        pygame.display.flip()

    def run(self) -> None:
        try:
            while self.running:
                dt = self.clock.tick(TARGET_FPS) / 1000.0
                fps = self.clock.get_fps()
                self.handle_events()
                self.update(dt)
                self.draw(fps)
        finally:
            pygame.mouse.set_visible(True)
            pygame.quit()


def main() -> None:
    from scene_manager import main as survival_main

    survival_main()


if __name__ == "__main__":
    main()
