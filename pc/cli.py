"""PC state machine CLI — hybrid architecture (ESP32-S3 car + PC brain).

Modes:
  --camera local     Use PC webcam for person detection
  --camera udp       Receive camera stream from ESP32-S3 over UDP
  --manual           Start in manual mode (web joystick / keyboard)
"""

from __future__ import annotations

import argparse
import logging
import signal
import socket
import time

import cv2
import numpy as np

from state_machine import (
    CameraStream,
    DriveCommand,
    Kinematics,
    RobotState,
    StateMachine,
    UdpVideoReceiver,
    load_config,
    send_motor_commands,
)

logger = logging.getLogger("pc_brain")


def clamp_speeds(ws: tuple[float, float, float], limit: float) -> tuple[float, float, float]:
    m = max(abs(w) for w in ws)
    if m > limit:
        s = limit / m
        return tuple(w * s for w in ws)  # type: ignore[return-value]
    return ws


def main() -> None:
    parser = argparse.ArgumentParser(description="GLaDOS robot PC brain")
    parser.add_argument("--config", default="config.yaml", help="Path to config YAML")
    parser.add_argument(
        "--camera",
        choices=["local", "udp"],
        default="local",
        help="Camera source: local webcam or UDP stream from ESP32-S3",
    )
    parser.add_argument(
        "--esp32-ip",
        default=None,
        help="ESP32-S3 IP address (overrides config.yaml esp32.ip)",
    )
    parser.add_argument(
        "--manual",
        action="store_true",
        help="Start in manual control mode",
    )
    args = parser.parse_args()

    config = load_config(args.config)

    # config.yaml nests ESP32 settings under "esp32"; --esp32-ip wins.
    esp32_cfg = config.get("esp32") or {}
    esp32_ip = args.esp32_ip or esp32_cfg.get("ip")
    if not esp32_ip:
        raise SystemExit("No ESP32 IP: pass --esp32-ip or set esp32.ip in config.yaml")
    cmd_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    sm = StateMachine(config)
    if args.manual:
        sm.state = RobotState.MANUAL

    kin = Kinematics(
        wheel_base_radius=config.get("wheel_base_radius", 0.15),
        wheel_angles_deg=config.get("wheel_angles_deg", [0, 120, 240]),
    )
    max_wheel_speed = config.get("max_wheel_speed_mps", 0.6)

    # --- camera ---
    if args.camera == "local":
        cam = CameraStream(
            camera_index=config.get("camera_index", 0),
            width=config.get("camera_width", 640),
            height=config.get("camera_height", 480),
            fps=config.get("camera_fps", 30),
        )
        cam.start()
        get_frame = cam.read
    else:
        cam = UdpVideoReceiver(
            port=int(esp32_cfg.get("udp_vid_port", 4211)),
            allowed_ip=esp32_ip,
        )
        cam.start()
        get_frame = cam.read

    # --- state ---
    running = True
    tof_distance_m: float | None = None  # wire in from ESP32-S3 telemetry UDP

    signal.signal(signal.SIGINT, lambda *_: globals().update(running=False) or sm.set_autonomous(RobotState.IDLE))  # type: ignore[misc]

    logger.info("PC brain started. State: %s", sm.state.value)
    last_fast = time.monotonic()
    last_slow = time.monotonic()

    try:
        while running:
            now = time.monotonic()

            # --- fast reflex loop (~30 Hz) ---
            if now - last_fast >= 1.0 / 30.0:
                dt = now - last_fast
                last_fast = now

                frame = get_frame()
                if frame is not None:
                    drive_cmd = sm.update_fast(frame, tof_distance_m, dt)
                    ws = kin.inverse(drive_cmd.vx, drive_cmd.vy, drive_cmd.omega)
                    ws = clamp_speeds(ws, max_wheel_speed)
                    send_motor_commands(cmd_sock, esp32_ip, ws)
                    logger.debug(
                        "fast: state=%s vx=%.2f vy=%.2f om=%.2f ws=%s",
                        sm.state.value, drive_cmd.vx, drive_cmd.vy, drive_cmd.omega, ws,
                    )

            # --- slow brain loop (~1-2 Hz) ---
            if now - last_slow >= 1.0:
                dt = now - last_slow
                last_slow = now
                # audio_text = check_voice_activity()  # wire in mic stream from ESP32-S3
                audio_text = None
                sm.update_slow(audio_text)

            time.sleep(0.005)

    finally:
        send_motor_commands(cmd_sock, esp32_ip, (0.0, 0.0, 0.0))
        cmd_sock.close()
        if args.camera == "local":
            cam.stop()
        else:
            cam.stop()
        logger.info("PC brain stopped")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    main()
