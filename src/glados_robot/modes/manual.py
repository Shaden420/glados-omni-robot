"""Manual control mode — drive from keyboard/gamepad/web joystick.

Accepts velocity commands from an external source (UDP web joystick, keyboard,
etc.) and passes them straight to the motors. No autonomous behavior.
"""

from __future__ import annotations

from typing import Final

from .base import ModeBase, ModeCommand


class ManualMode(ModeBase):
    name: Final = "manual"

    def __init__(self, config) -> None:  # noqa: ANN001
        super().__init__(config)
        self._vx = 0.0
        self._vy = 0.0
        self._omega = 0.0
        self._decay = 0.8  # per-second decay when no new command

    def set_command(self, vx: float, vy: float, omega: float) -> None:
        self._vx = vx
        self._vy = vy
        self._omega = omega

    def update(self, person, dt: float, voice_heard: str | None) -> ModeCommand:  # noqa: ANN001
        # Decay toward zero so releasing the joystick stops the robot
        decay = self._decay ** dt
        self._vx *= decay
        self._vy *= decay
        self._omega *= decay

        cmd = ModeCommand(vx=self._vx, vy=self._vy, omega=self._omega)

        # Snap small values to zero
        if abs(cmd.vx) < 0.02:
            cmd.vx = 0.0
        if abs(cmd.vy) < 0.02:
            cmd.vy = 0.0
        if abs(cmd.omega) < 0.02:
            cmd.omega = 0.0

        return cmd
