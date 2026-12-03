"""Tests for the 3-wheel omni kinematics."""

from __future__ import annotations

from glados_robot.kinematics import Kinematics


def test_inverse_then_forward_roundtrip():
    """Forward kinematics should invert inverse kinematics."""
    k = Kinematics(wheel_base_radius=0.15, wheel_angles_deg=[0, 120, 240])
    vx, vy, omega = 0.5, -0.2, 0.8
    wheels = k.inverse(vx, vy, omega)
    vx2, vy2, omega2 = k.forward(wheels.w0, wheels.w1, wheels.w2)
    assert abs(vx - vx2) < 1e-6
    assert abs(vy - vy2) < 1e-6
    assert abs(omega - omega2) < 1e-6


def test_pure_rotation_equal_wheel_speeds():
    """Pure rotation should drive all wheels at the same speed (kiwi drive)."""
    k = Kinematics(wheel_base_radius=0.15, wheel_angles_deg=[0, 120, 240])
    wheels = k.inverse(0.0, 0.0, 1.0)
    assert abs(wheels.w0 - wheels.w1) < 1e-6
    assert abs(wheels.w1 - wheels.w2) < 1e-6
    # All same sign (sign depends on convention; here they're all negative)
    assert wheels.w0 * wheels.w1 > 0
    assert wheels.w1 * wheels.w2 > 0


def test_pure_translation_no_net_rotation():
    """Pure translation should produce wheel speeds that sum to ~0 (no spin)."""
    k = Kinematics(wheel_base_radius=0.15, wheel_angles_deg=[0, 120, 240])
    wheels = k.inverse(0.5, 0.0, 0.0)
    assert abs(wheels.w0 + wheels.w1 + wheels.w2) < 1e-6


def test_clamp_limits_max_wheel():
    """WheelSpeeds.clamp should scale all speeds so max == limit."""
    from glados_robot.kinematics import WheelSpeeds

    ws = WheelSpeeds(1.0, 0.5, -0.5)
    clamped = ws.clamp(0.4)
    assert abs(max(abs(c) for c in clamped.as_list()) - 0.4) < 1e-6


def test_sideways_motion():
    """Pure sideways motion (vy) should produce a consistent pattern."""
    k = Kinematics(wheel_base_radius=0.15, wheel_angles_deg=[0, 120, 240])
    wheels = k.inverse(0.0, 0.5, 0.0)
    # Wheels should differ since they point in different directions
    assert not (abs(wheels.w0 - wheels.w1) < 1e-6 and abs(wheels.w1 - wheels.w2) < 1e-6)
