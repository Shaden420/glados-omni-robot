"""Follow-and-comment mode.

Tracks the nearest person and drives to keep them centered at a set distance.
Says GLaDOS lines when the person is found, lost, or at distance.
"""

from __future__ import annotations

import time
from typing import Final

from .base import ModeBase, ModeCommand


class FollowMode(ModeBase):
    name: Final = "follow"

    def __init__(self, config) -> None:  # noqa: ANN001
        super().__init__(config)
        self._last_say = 0.0
        self._say_interval = 6.0  # seconds between comments
        self._person_seen = False

    def update(self, person, dt: float, voice_heard: str | None) -> ModeCommand:  # noqa: ANN001
        cmd = ModeCommand()

        if person is None or person.confidence < self.config.perception.min_confidence:
            if self._person_seen:
                self._person_seen = False
                cmd.say = "Where did you go? Come back. I have more testing to do."
                cmd.say_priority = 1
            # Slowly rotate to search
            cmd.omega = 0.5
            return cmd

        self._person_seen = True
        target_dist = self.config.perception.follow_distance_m
        deadband = self.config.perception.centering_deadband

        # Distance error (use bbox height as proxy if distance_m unavailable)
        dist_err = 0.0
        if person.distance_m is not None:
            dist_err = person.distance_m - target_dist
        elif person.height > 0:
            # rough proxy: bigger = closer
            dist_err = 0.5 - person.height  # tune this

        # Lateral error: center x offset from image center (0.5)
        lat_err = person.x - 0.5

        # Drive: move forward/back to fix distance, strafe left/right to center, rotate slightly
        cmd.vx = max(-0.4, min(0.4, dist_err * 0.5)) * self.config.modes.follow_speed_mps / 0.3
        cmd.vy = max(-0.4, min(0.4, -lat_err * 0.6)) * self.config.modes.follow_speed_mps / 0.3

        # Deadband: stop if close enough and centered
        if abs(dist_err) < 0.15 and abs(lat_err) < deadband:
            cmd.vx = 0.0
            cmd.vy = 0.0
            cmd.omega = 0.0

        # Periodic GLaDOS commentary
        now = time.monotonic()
        if now - self._last_say > self._say_interval:
            self._last_say = now
            if abs(lat_err) < deadband and abs(dist_err) < 0.15:
                cmd.say = "You're doing wonderfully. Truly. A triumph of mediocrity."
            else:
                cmd.say = "Try to keep still. It makes the tracking so much easier."
            cmd.say_priority = 0

        return cmd
