"""Behavior modes for the robot.

Each mode is a state machine that receives person tracks and voice events,
and emits drive commands + things to say.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ModeCommand:
    """Output of a mode update."""

    vx: float = 0.0  # m/s, forward positive
    vy: float = 0.0  # m/s, left positive
    omega: float = 0.0  # rad/s, CCW positive
    say: str | None = None  # text to speak
    say_priority: int = 0  # higher = interrupt current speech


class ModeBase:
    """Base class for behavior modes."""

    name: str = "base"

    def __init__(self, config) -> None:  # noqa: ANN001
        self.config = config

    def enter(self) -> None:
        """Called when this mode becomes active."""

    def exit(self) -> None:
        """Called when this mode is left."""

    def update(
        self,
        person,  # TrackedPerson | None
        dt: float,
        voice_heard: str | None,
    ) -> ModeCommand:
        """Compute drive command + optional speech for this tick."""
        raise NotImplementedError
