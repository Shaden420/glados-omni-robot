"""Motor driver abstraction for the 3-wheel omni base.

Supported backends:
- ``mock`` — prints commands, no hardware (for development / testing)
- ``esp32_uart`` — sends wheel speed commands to an ESP32 over UART
- ``pi_hat`` — placeholder for a Pi HAT I2C/PWM driver

Each wheel speed is in m/s, positive = forward along the wheel's drive
direction.  The driver is responsible for converting to PWM/duty cycle.
"""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from typing import Final

logger = logging.getLogger(__name__)


class MotorDriver(ABC):
    """Abstract motor driver."""

    @abstractmethod
    def set_speeds(self, w0: float, w1: float, w2: float) -> None:
        """Set target wheel speeds in m/s."""

    @abstractmethod
    def stop(self) -> None:
        """Stop all motors immediately."""

    @abstractmethod
    def cleanup(self) -> None:
        """Release resources."""


class MockMotorDriver(MotorDriver):
    """No-op driver that logs commands. Safe for development."""

    def set_speeds(self, w0: float, w1: float, w2: float) -> None:
        logger.info("[MOCK] wheel speeds: w0=%.3f w1=%.3f w2=%.3f m/s", w0, w1, w2)

    def stop(self) -> None:
        logger.info("[MOCK] motors stopped")

    def cleanup(self) -> None:
        pass


class Esp32UartMotorDriver(MotorDriver):
    """Send wheel speed commands to an ESP32 motor controller over UART.

    The ESP32 firmware is expected to parse lines like::

        S 0.34 -0.12 0.05\n

    and acknowledge with ``OK``.  See ``hardware/electronics/esp32_motor_controller.ino``.
    """

    def __init__(self, port: str = "/dev/ttyAMA0", baud: int = 115200, timeout: float = 0.1) -> None:
        try:
            import serial  # type: ignore
        except ImportError as exc:  # pragma: no cover - pyserial missing
            raise RuntimeError("pyserial required for esp32_uart driver") from exc

        self.port: Final[str] = port
        self.baud: Final[int] = baud
        self._serial: Final = serial.Serial(port, baud, timeout=timeout)
        time.sleep(2.0)  # let ESP32 reset after DTR toggle
        self._serial.reset_input_buffer()
        logger.info("ESP32 motor driver on %s @ %d", port, baud)

    def set_speeds(self, w0: float, w1: float, w2: float) -> None:
        cmd = f"S {w0:.3f} {w1:.3f} {w2:.3f}\n"
        self._serial.write(cmd.encode("ascii"))
        self._serial.flush()

    def stop(self) -> None:
        self._serial.write(b"S 0.000 0.000 0.000\n")
        self._serial.flush()

    def cleanup(self) -> None:
        self.stop()
        self._serial.close()


class PiHatMotorDriver(MotorDriver):
    """Placeholder for a Pi HAT (I2C/PWM) motor driver.

    Implement the actual HAT protocol here (e.g. PCA9685 + TB6612).
    """

    def __init__(self, **kwargs: object) -> None:
        logger.warning("PiHatMotorDriver is a stub — no hardware output")

    def set_speeds(self, w0: float, w1: float, w2: float) -> None:
        logger.debug("[PI_HAT] w0=%.3f w1=%.3f w2=%.3f", w0, w1, w2)

    def stop(self) -> None:
        logger.debug("[PI_HAT] stop")

    def cleanup(self) -> None:
        pass


def create_driver(
    kind: str = "mock",
    port: str = "/dev/ttyAMA0",
    baud: int = 115200,
) -> MotorDriver:
    """Factory for motor drivers."""
    if kind == "mock":
        return MockMotorDriver()
    if kind == "esp32_uart":
        return Esp32UartMotorDriver(port=port, baud=baud)
    if kind == "pi_hat":
        return PiHatMotorDriver()
    raise ValueError(f"Unknown motor driver: {kind}")
