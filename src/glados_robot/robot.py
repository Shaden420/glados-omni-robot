"""Main robot orchestrator.

Ties together perception, drive, voice, and modes into one control loop.
Designed so each piece can be swapped out (mock for dev, real for the Pi).
"""

from __future__ import annotations

import logging
import math
import signal
import time
from typing import Final

import cv2  # type: ignore

from .config import AppConfig, load_config
from .kinematics import Kinematics, WheelSpeeds
from .motor_driver import MotorDriver, create_driver
from .modes import MODES, ModeBase
from .perception import MediapipeDetector, PersonTracker, create_tof_sensor
from .voice import GLaDosPersona, PiperTts, WhisperAsr

logger = logging.getLogger("glados")


class Robot:
    """The robot: runs the main sense -> think -> act loop."""

    def __init__(self, config: AppConfig | None = None, sim: bool = False) -> None:
        self.config = config or load_config()
        self.sim = sim
        self._running = False

        # --- hardware abstractions ---
        self.kinematics = Kinematics(
            wheel_base_radius=self.config.robot.wheel_base_radius,
            wheel_angles_deg=self.config.robot.wheel_angles_deg,
        )
        if sim:
            self.driver: MotorDriver = create_driver("mock")
        else:
            self.driver = create_driver(
                self.config.robot.motor_driver,
                port=self.config.robot.motor_serial_port,
                baud=self.config.robot.motor_serial_baud,
            )

        # --- perception ---
        self.detector = MediapipeDetector(
            min_confidence=self.config.perception.min_confidence
        )
        self.tracker = PersonTracker(
            alpha=0.3,
            bbox_height_to_m=None,  # calibrate later
        )
        self.tof = create_tof_sensor(self.config.perception.tof_sensor)

        # --- voice ---
        self.asr = WhisperAsr(model_size=self.config.voice.asr_model)
        self.persona = GLaDosPersona(
            model_path=self.config.voice.llm_model_path,
            ctx_size=self.config.voice.llm_ctx_size,
            system_prompt=self.config.voice.system_prompt,
        )
        self.tts = PiperTts(
            voice_path=self.config.voice.tts_voice_path,
            output_device=self.config.audio.output_device,
        )

        # --- modes ---
        mode_cls = MODES[self.config.modes.default]
        self.mode: ModeBase = mode_cls(self.config)
        self.mode.enter()

        # --- camera ---
        self._cap: cv2.VideoCapture | None = None

        # --- state ---
        self._last_voice_text: str | None = None
        self._speaking = False

        # --- signal handling ---
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

    # ------------------------------------------------------------------
    # lifecycle
    # ------------------------------------------------------------------
    def _signal_handler(self, signum, frame):  # noqa: ANN001
        logger.info("Signal %s received, shutting down", signum)
        self.stop()

    def stop(self) -> None:
        self._running = False

    def start_camera(self) -> None:
        self._cap = cv2.VideoCapture(self.config.perception.camera_index)
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.config.perception.camera_width)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.config.perception.camera_height)
        self._cap.set(cv2.CAP_PROP_FPS, self.config.perception.camera_fps)
        if not self._cap.isOpened():
            raise RuntimeError("Could not open camera")

    def stop_camera(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None

    # ------------------------------------------------------------------
    # main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        if self.sim:
            self._run_sim()
            return

        self.start_camera()
        self._running = True
        logger.info("Robot loop started in mode: %s", self.mode.name)

        last = time.monotonic()
        try:
            while self._running:
                now = time.monotonic()
                dt = now - last
                last = now

                # --- sense ---
                ret, frame = self._cap.read()
                if not ret:
                    logger.warning("Empty camera frame")
                    continue
                persons = self.detector.detect(frame)
                tracked = self.tracker.update(persons)

                # --- voice input (non-blocking check would go here) ---
                voice_text = None  # placeholder: wire VAD + ASR here

                # --- think ---
                cmd = self.mode.update(tracked, dt, voice_text)
                if voice_text and not self._speaking:
                    reply = self.persona.say(voice_text)
                    self._speak(reply.text)

                # --- safety: ToF auto-brake overrides everything ---
                tof_reading = self.tof.read()
                if (
                    tof_reading.distance_m is not None
                    and tof_reading.distance_m < self.config.perception.tof_brake_distance_m
                ):
                    logger.debug("ToF brake: obstacle at %.2f m", tof_reading.distance_m)
                    cmd.vx = 0.0
                    cmd.vy = 0.0
                    cmd.omega = 0.0

                # --- act ---
                wheel_speeds = self.kinematics.inverse(cmd.vx, cmd.vy, cmd.omega)
                wheel_speeds = wheel_speeds.clamp(self.config.robot.max_wheel_speed_mps)
                self.driver.set_speeds(wheel_speeds.w0, wheel_speeds.w1, wheel_speeds.w2)

                # --- speak if mode requested ---
                if cmd.say and not self._speaking:
                    self._speak(cmd.say, priority=cmd.say_priority)

                # throttle to camera FPS
                elapsed = time.monotonic() - now
                target = 1.0 / self.config.perception.camera_fps
                if elapsed < target:
                    time.sleep(target - elapsed)
        finally:
            self.stop_camera()
            self.driver.stop()
            self.driver.cleanup()
            self.detector.close()
            self.tts.close()
            logger.info("Robot loop stopped")

    def _run_sim(self) -> None:
        """Simulation mode: no hardware, logs drive commands and detections."""
        self._running = True
        logger.info("Simulation mode started (no hardware)")
        fake_person = None
        try:
            while self._running:
                # Simulate a person moving across frame then leaving
                t = time.monotonic()
                if 5 < t % 20 < 15:
                    FakePerson = type(
                        "FakePerson",
                        (),
                        {
                            "x": 0.5 + 0.3 * math.sin(t),
                            "y": 0.5,
                            "width": 0.3,
                            "height": 0.4,
                            "confidence": 0.9,
                            "distance_m": 1.2,
                        },
                    )
                    fake_person = FakePerson()
                else:
                    fake_person = None

                tracked = self.tracker.update([fake_person] if fake_person else [])
                cmd = self.mode.update(tracked, 0.05, None)
                wheel_speeds = self.kinematics.inverse(cmd.vx, cmd.vy, cmd.omega)
                wheel_speeds = wheel_speeds.clamp(self.config.robot.max_wheel_speed_mps)
                self.driver.set_speeds(wheel_speeds.w0, wheel_speeds.w1, wheel_speeds.w2)
                if cmd.say:
                    logger.info("[MODE SAYS]: %s", cmd.say)
                time.sleep(0.05)
        finally:
            self.driver.stop()
            self.driver.cleanup()
            logger.info("Simulation stopped")

    # ------------------------------------------------------------------
    # voice helpers
    # ------------------------------------------------------------------
    def _speak(self, text: str, priority: int = 0) -> None:
        if self._speaking and priority < 1:
            return
        self._speaking = True
        try:
            self.tts.speak(text)
        finally:
            self._speaking = False


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="GLaDOS omniwheel robot")
    parser.add_argument("--config", default="config.yaml", help="Path to config YAML")
    parser.add_argument("--sim", action="store_true", help="Simulation mode (no hardware)")
    parser.add_argument("--mode", choices=["follow", "peekaboo", "free_roam"],
                        help="Override default mode")
    args = parser.parse_args()

    config = load_config(args.config)
    if args.mode:
        config.modes.default = args.mode

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    robot = Robot(config=config, sim=args.sim)
    robot.run()


if __name__ == "__main__":
    main()
