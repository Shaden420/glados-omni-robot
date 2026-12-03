"""Inverse kinematics for a 3-wheel omni base at 120° (kiwi drive).

Three omni wheels are mounted 120° apart around the robot center.  Each wheel's
drive direction is tangential (90° offset from its radial mounting angle), which
is the standard kiwi drive arrangement.  This lets the robot move in any
direction (vx, vy) and rotate (omega) independently.

Wheel i at radial angle phi_i, drive direction theta_i = phi_i + 90°:

    v_wheel_i = vx*cos(theta_i) + vy*sin(theta_i) - omega * L

where L is the wheel base radius (center to wheel contact point).

The forward kinematics (wheel speeds -> robot velocity) is the pseudo-inverse
of this matrix and is used for odometry if encoders are present.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


@dataclass
class WheelSpeeds:
    """Per-wheel target speeds in m/s (positive = forward along drive dir)."""

    w0: float
    w1: float
    w2: float

    def as_list(self) -> list[float]:
        return [self.w0, self.w1, self.w2]

    def clamp(self, limit: float) -> "WheelSpeeds":
        m = max(abs(self.w0), abs(self.w1), abs(self.w2))
        if m > limit:
            s = limit / m
            return WheelSpeeds(self.w0 * s, self.w1 * s, self.w2 * s)
        return self


class Kinematics:
    """Convert between robot velocity (vx, vy, omega) and wheel speeds."""

    def __init__(
        self,
        wheel_base_radius: float = 0.15,
        wheel_angles_deg: list[float] | None = None,
    ) -> None:
        self.L = float(wheel_base_radius)
        if wheel_angles_deg is None:
            wheel_angles_deg = [0.0, 120.0, 240.0]
        self.phi = [math.radians(a) for a in wheel_angles_deg]

        # Build the kinematics matrix A such that: wheel_speeds = A @ [vx, vy, omega]
        rows: list[list[float]] = []
        for phi_i in self.phi:
            theta_i = phi_i + math.pi / 2.0  # tangential drive direction
            rows.append(
                [
                    math.cos(theta_i),
                    math.sin(theta_i),
                    -1.0,  # sin(phi_i - theta_i) == sin(-90°) == -1
                ]
            )
        self.A = np.array(rows, dtype=float)  # shape (3, 3)
        self.A_inv = np.linalg.inv(self.A)  # for forward kinematics / odometry

    def inverse(self, vx: float, vy: float, omega: float) -> WheelSpeeds:
        """Robot velocity -> per-wheel speeds (m/s)."""
        target = np.array([vx, vy, omega], dtype=float)
        wheel_speeds = self.A @ target
        return WheelSpeeds(float(wheel_speeds[0]), float(wheel_speeds[1]), float(wheel_speeds[2]))

    def forward(self, w0: float, w1: float, w2: float) -> tuple[float, float, float]:
        """Wheel speeds -> robot velocity (vx, vy, omega)."""
        wheel_speeds = np.array([w0, w1, w2], dtype=float)
        vel = self.A_inv @ wheel_speeds
        return float(vel[0]), float(vel[1]), float(vel[2])
