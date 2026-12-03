"""Time-of-Flight (VL53L0X) obstacle detection for crash prevention.

Used for local auto-brake: if an obstacle is closer than a threshold, motors
stop immediately regardless of what the higher-level mode commands. This runs
on the car (Pi 5 or ESP32-S3) so it works even if WiFi/PC goes down.
"""

from __future__ import annotations

import time
from dataclasses import dataclass


@dataclass
class ToFReading:
    distance_m: float | None  # None = no reading / timeout
    timestamp: float


class ToFSensor:
    """Abstract ToF sensor."""

    def read(self) -> ToFReading:
        raise NotImplementedError

    def close(self) -> None:
        pass


class VL53L0XSensor(ToFSensor):
    """VL53L0X Time-of-Flight sensor over I2C.

    Requires: pip install adafruit-circuitpython-vl53l0x
    Wiring: SDA/SCL to Pi GPIO, VCC to 3V3, GND to GND.
    """

    def __init__(self, i2c_bus: int = 1, address: int = 0x29) -> None:
        try:
            import board  # type: ignore
            import busio  # type: ignore
            import adafruit_vl53l0x  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "adafruit-circuitpython-vl53l0x required for VL53L0XSensor"
            ) from exc
        self._i2c = busio.I2C(board.SCL, board.SDA)
        self._sensor = adafruit_vl53l0x.VL53L0X(self._i2c)
        self._sensor.measurement_timing_budget = 20000  # 20 ms for faster reads

    def read(self) -> ToFReading:
        try:
            mm = self._sensor.range  # millimeters
            return ToFReading(distance_m=mm / 1000.0, timestamp=time.monotonic())
        except Exception:  # noqa: BLE001 - sensor read can fail transiently
            return ToFReading(distance_m=None, timestamp=time.monotonic())

    def close(self) -> None:
        pass


class MockToFSensor(ToFSensor):
    """No-op ToF for development / testing."""

    def __init__(self, distance_m: float = 99.0) -> None:
        self.distance_m = distance_m

    def read(self) -> ToFReading:
        return ToFReading(distance_m=self.distance_m, timestamp=time.monotonic())


def create_tof_sensor(kind: str = "mock", **kwargs) -> ToFSensor:
    if kind == "vl53l0x":
        return VL53L0XSensor(**kwargs)
    if kind == "mock":
        return MockToFSensor(**kwargs)
    raise ValueError(f"Unknown ToF sensor: {kind}")
