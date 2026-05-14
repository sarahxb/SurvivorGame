"""
Hunger / thirst drain, penalties, and consumable application.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SurvivalState:
    hunger: float = 100.0
    thirst: float = 100.0
    # per second drain (tuned for ~10–15 min to critical if ignored)
    hunger_drain: float = 0.11
    thirst_drain: float = 0.14

    def update(
        self,
        dt: float,
        in_safe_zone: bool,
        *,
        hunger_mult: float = 1.0,
        thirst_mult: float = 1.0,
    ) -> tuple[float, float]:
        """
        Returns (health_penalty_per_sec_suggested, move_slow_factor 0..1).
        Safe zone (Chamber): no drain.
        """
        if in_safe_zone:
            return 0.0, 0.0
        hm = max(0.25, min(2.5, hunger_mult))
        tm = max(0.25, min(2.5, thirst_mult))
        self.hunger = max(0.0, self.hunger - self.hunger_drain * hm * dt)
        self.thirst = max(0.0, self.thirst - self.thirst_drain * tm * dt)
        low = min(self.hunger, self.thirst)
        health_penalty = 0.0
        slow = 0.0
        if low < 25.0:
            t = (25.0 - low) / 25.0
            health_penalty = 3.0 * t
            slow = 0.35 * t
        elif low < 45.0:
            t = (45.0 - low) / 20.0
            slow = 0.12 * t
        return health_penalty, slow

    def eat(self, amount: float = 35.0) -> None:
        self.hunger = min(100.0, self.hunger + amount)

    def drink(self, amount: float = 40.0) -> None:
        self.thirst = min(100.0, self.thirst + amount)
