"""
Reusable particle system: bursts, trails, shells, smoke, blood, dust.
"""

from __future__ import annotations

import math
import random
from typing import List, Tuple

import pygame


class Particle:
    def __init__(
        self,
        x: float,
        y: float,
        vx: float,
        vy: float,
        color: Tuple[int, int, int],
        size: float,
        lifetime: float,
        shrink: bool = True,
        gravity: float = 0.0,
    ) -> None:
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.color = color
        self.size = size
        self.max_life = lifetime
        self.life = lifetime
        self.shrink = shrink
        self.gravity = gravity

    @property
    def alive(self) -> bool:
        return self.life > 0

    def update(self, dt: float) -> None:
        self.life -= dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.vy += self.gravity * dt * 60
        damp = max(0.0, 1.0 - 2.8 * dt)
        self.vx *= damp
        self.vy *= damp

    def draw(self, surface: pygame.Surface, camera) -> None:
        if self.life <= 0:
            return
        t = self.life / self.max_life if self.max_life > 0 else 0
        alpha = int(255 * min(1.0, t * 1.2))
        size = max(1.0, self.size * (t if self.shrink else 1.0))
        sx, sy = camera.world_to_screen(self.x, self.y)
        sw, sh = surface.get_size()
        margin = 64
        if sx < -margin or sy < -margin or sx > sw + margin or sy > sh + margin:
            return
        r = int(size)
        if r < 1:
            return
        s = pygame.Surface((r * 2 + 2, r * 2 + 2), pygame.SRCALPHA)
        c = (*self.color[:3], alpha)
        pygame.draw.circle(s, c, (r + 1, r + 1), r)
        surface.blit(s, (sx - r - 1, sy - r - 1))


class ParticleSystem:
    """Central particle bucket; add factory methods for gameplay effects."""

    def __init__(self) -> None:
        self.particles: List[Particle] = []

    def add(self, p: Particle) -> None:
        self.particles.append(p)

    def burst(
        self,
        x: float,
        y: float,
        count: int,
        speed: float,
        colors: List[Tuple[int, int, int]],
        life: float,
        size: float = 4.0,
        spread: float = math.tau,
        base_angle: float = 0.0,
    ) -> None:
        for _ in range(count):
            ang = base_angle + random.uniform(-spread / 2, spread / 2)
            sp = speed * random.uniform(0.4, 1.0)
            vx = math.cos(ang) * sp
            vy = math.sin(ang) * sp
            col = random.choice(colors)
            self.add(Particle(x, y, vx, vy, col, size * random.uniform(0.5, 1.2), life))

    def muzzle_flash(self, x: float, y: float, direction: float) -> None:
        colors = [(255, 240, 180), (255, 200, 120), (255, 255, 220)]
        self.burst(x, y, 12, 240.0, colors, 0.11, size=3.5, spread=0.75, base_angle=direction)
        self.burst(x, y, 6, 110.0, [(255, 255, 255)], 0.07, size=2.2, spread=0.45, base_angle=direction)

    def muzzle_smoke(self, x: float, y: float, direction: float) -> None:
        """Translucent smoke puffs when firing."""
        colors = [(160, 165, 175), (140, 145, 155), (120, 125, 135)]
        self.burst(x, y, 6, 55.0, colors, 0.35, size=5.0, spread=0.9, base_angle=direction + math.pi)

    def shell_casing(self, x: float, y: float, direction: float) -> None:
        """Eject brass sideways / backward with arc."""
        ang = direction + math.pi / 2 + random.uniform(-0.3, 0.3)
        sp = random.uniform(120, 200)
        vx = math.cos(ang) * sp
        vy = math.sin(ang) * sp
        self.add(
            Particle(
                x + random.uniform(-2, 2),
                y + random.uniform(-2, 2),
                vx,
                vy,
                (200, 170, 90),
                random.uniform(2.0, 3.0),
                0.45,
                gravity=0.012,
            )
        )

    def explosion(self, x: float, y: float) -> None:
        colors = [(255, 100, 40), (255, 180, 60), (200, 60, 30), (255, 220, 100)]
        self.burst(x, y, 28, 180.0, colors, 0.55, size=6.0, spread=math.tau)
        self.burst(x, y, 12, 80.0, [(80, 80, 90)], 0.4, size=3.0, spread=math.tau)

    def blood_splatter(self, x: float, y: float) -> None:
        """Heavier blood particles for kills."""
        colors = [(140, 20, 30), (110, 15, 22), (90, 12, 18)]
        self.burst(x, y, 18, 140.0, colors, 0.45, size=4.5, spread=math.tau)
        self.burst(x, y, 10, 70.0, [(60, 10, 14)], 0.35, size=2.5, spread=math.tau)

    def blood_hit_wound(self, x: float, y: float) -> None:
        """Small blood flecks when a zombie is hurt (non-lethal)."""
        colors = [(130, 22, 32), (95, 16, 24), (75, 12, 18)]
        self.burst(x, y, 7, 95.0, colors, 0.28, size=2.8, spread=math.tau)
        self.burst(x, y, 4, 45.0, [(70, 14, 20)], 0.2, size=1.8, spread=math.tau)

    def hit_spark(self, x: float, y: float) -> None:
        """Brief impact glint on bullet contact."""
        colors = [(255, 255, 255), (255, 230, 160), (255, 200, 120)]
        self.burst(x, y, 5, 200.0, colors, 0.07, size=2.0, spread=math.tau)
        self.burst(x, y, 3, 80.0, [(200, 210, 230)], 0.05, size=1.2, spread=math.tau)

    def bullet_trail(self, x: float, y: float, vx: float, vy: float) -> None:
        spd = math.hypot(vx, vy) or 1.0
        nx = -vx / spd
        ny = -vy / spd
        px = x + nx * 6 + random.uniform(-2, 2)
        py = y + ny * 6 + random.uniform(-2, 2)
        self.add(
            Particle(
                px,
                py,
                nx * random.uniform(15, 45),
                ny * random.uniform(15, 45),
                (145, 152, 168),
                random.uniform(2.2, 4.8),
                0.22,
            )
        )

    def foot_dust(self, x: float, y: float) -> None:
        """Dust puffs when moving on dry ground."""
        self.burst(
            x + random.uniform(-4, 4),
            y + random.uniform(-4, 4),
            3,
            35.0,
            [(150, 145, 130), (120, 118, 108)],
            0.25,
            size=3.0,
            spread=math.tau,
        )

    def update(self, dt: float) -> None:
        for p in self.particles:
            p.update(dt)
        self.particles = [p for p in self.particles if p.alive]

    def draw(self, surface: pygame.Surface, camera) -> None:
        for p in self.particles:
            p.draw(surface, camera)
