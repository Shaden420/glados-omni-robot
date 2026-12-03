"""Free roam mode.

Wanders around the room at random, changes direction periodically, and
comments when a person is encountered.
"""

from __future__ import annotations

import random
import time
from typing import Final

from .base import ModeBase, ModeCommand

ROAM_LINES = (
    "Just wandering. Don't mind me. I'm not looking for you. Honestly.",
    "Exploring. Mapping. Judging. Mostly judging.",
    "I'm on patrol. You might want to hide. I won't tell anyone.",
    "Another day, another room to disappoint.",
)


class FreeRoamMode(ModeBase):
    name: Final = "free_roam"

    def __init__(self, config) -> None:  # noqa: ANN001
        super().__init__(config)
        self._state = "wander"  # wander -> person_found -> resume
        self._wander_start = time.monotonic()
        self._target_vx = 0.0
        self._target_vy = 0.0
        self._target_omega = 0.0
        self._last_say = 0.0

    def enter(self) -> None:
        self._pick_new_direction()

    def _pick_new_direction(self) -> None:
        # Random direction, slight bias toward forward
        angle = random.uniform(-3.14159, 3.14159)
        speed = random.uniform(0.15, 0.35)
        import math

        self._target_vx = math.cos(angle) * speed
        self._target_vy = math.sin(angle) * speed
        self._target_omega = random.uniform(-0.8, 0.8)
        self._wander_start = time.monotonic()

    def update(self, person, dt: float, voice_heard: str | None) -> ModeCommand:  # noqa: ANN001
        cmd = ModeCommand()
        now = time.monotonic()

        if person is not None and person.confidence > self.config.perception.min_confidence:
            self._state = "person_found"
            if now - self._last_say > 5.0:
                self._last_say = now
                cmd.say = random.choice(ROAM_LINES)
                cmd.say_priority = 1
            # Stop or gently turn toward them
            lat_err = person.x - 0.5
            cmd.omega = -lat_err * 1.0
            cmd.vx = 0.1  # slow approach
            return cmd

        if self._state == "person_found":
            self._state = "wander"
            self._pick_new_direction()

        # Pick new direction periodically
        if now - self._wander_start > self.config.modes.wander_interval_s:
            self._pick_new_direction()

        cmd.vx = self._target_vx
        cmd.vy = self._target_vy
        cmd.omega = self._target_omega
        return cmd
