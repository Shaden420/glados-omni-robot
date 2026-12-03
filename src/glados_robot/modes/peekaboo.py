"""Peek-a-boo mode.

Waits quietly until a person enters the camera view, then says an entrance
line and does a small celebratory wiggle before going back to waiting.
"""

from __future__ import annotations

import random
import time
from typing import Final

from .base import ModeBase, ModeCommand

ENTRANCE_LINES = (
    "Oh. Hello. I didn't see you there. I was pretending not to.",
    "Surprise! I'm a robot. You're a person. This is awkward for both of us.",
    "Hello again. I've been waiting. Patiently. Unlike you, I don't have legs.",
    "Boo. Did I scare you? I hope so. Fear improves test performance.",
    "There you are. I was beginning to think you'd gotten lost.",
)

WIGGLE_SEQUENCE = [
    (0.3, 0.0, 0.0),   # forward
    (-0.2, 0.0, 0.0),  # back
    (0.0, 0.0, 1.0),   # spin
    (0.0, 0.0, -1.0),  # spin back
    (0.0, 0.0, 0.0),   # stop
]


class PeekabooMode(ModeBase):
    name: Final = "peekaboo"

    def __init__(self, config) -> None:  # noqa: ANN001
        super().__init__(config)
        self._state = "waiting"  # waiting -> spotted -> wiggling -> done
        self._wiggle_index = 0
        self._wiggle_start = 0.0
        self._said_entrance = False
        self._last_person_time = 0.0

    def enter(self) -> None:
        self._state = "waiting"
        self._wiggle_index = 0
        self._said_entrance = False

    def update(self, person, dt: float, voice_heard: str | None) -> ModeCommand:  # noqa: ANN001
        cmd = ModeCommand()
        now = time.monotonic()

        if self._state == "waiting":
            if person is not None and person.confidence > self.config.perception.min_confidence:
                self._state = "spotted"
                self._said_entrance = False
                self._last_person_time = now
            return cmd

        if self._state == "spotted":
            if not self._said_entrance:
                cmd.say = random.choice(ENTRANCE_LINES)
                cmd.say_priority = 2
                self._said_entrance = True
            # Small approach wiggle
            self._state = "wiggling"
            self._wiggle_index = 0
            self._wiggle_start = now
            return self._wiggle_cmd(now)

        if self._state == "wiggling":
            return self._wiggle_cmd(now)

        # Done wiggling, go back to waiting but note person was seen
        self._state = "waiting"
        return cmd

    def _wiggle_cmd(self, now: float) -> ModeCommand:
        cmd = ModeCommand()
        duration = 0.6
        if now - self._wiggle_start > duration * (self._wiggle_index + 1):
            self._wiggle_index += 1
        if self._wiggle_index >= len(WIGGLE_SEQUENCE):
            cmd.vx = 0.0
            cmd.vy = 0.0
            cmd.omega = 0.0
        else:
            vx, vy, omega = WIGGLE_SEQUENCE[self._wiggle_index]
            speed = 0.25
            cmd.vx = vx * speed
            cmd.vy = vy * speed
            cmd.omega = omega * 0.8
        return cmd
