"""Configuration loader for the GLaDOS robot."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class RobotConfig:
    wheel_base_radius: float = 0.15
    max_wheel_speed_mps: float = 0.6
    max_angular_vel_rps: float = 2.0
    wheel_angles_deg: list[float] = field(default_factory=lambda: [0.0, 120.0, 240.0])
    motor_driver: str = "mock"
    motor_serial_port: str = "/dev/ttyAMA0"
    motor_serial_baud: int = 115200


@dataclass
class PerceptionConfig:
    camera_index: int = 0
    camera_width: int = 640
    camera_height: int = 480
    camera_fps: int = 15
    detector: str = "mediapipe"
    min_confidence: float = 0.5
    follow_distance_m: float = 1.0
    centering_deadband: float = 0.1
    # Time-of-Flight crash prevention
    tof_sensor: str = "mock"  # "vl53l0x" or "mock"
    tof_brake_distance_m: float = 0.30


@dataclass
class VoiceConfig:
    mic_index: int | None = None
    wake_word: bool = False
    asr_model: str = "tiny"
    llm_model_path: str = "models/glados-2b.q4_0.gguf"
    llm_ctx_size: int = 2048
    tts_engine: str = "piper"
    tts_voice_path: str = "voices/glados.onnx"
    system_prompt: str = (
        "You are GLaDOS. You are sarcastic, passive-aggressive, and slightly "
        "cruel but funny. Keep responses short (one or two sentences). You are "
        "talking to someone you are testing. Be witty, not mean."
    )


@dataclass
class ModesConfig:
    default: str = "follow"
    follow_speed_mps: float = 0.3
    wander_interval_s: float = 8.0


@dataclass
class AudioConfig:
    output_device: str = "default"
    volume: float = 0.8


@dataclass
class AppConfig:
    robot: RobotConfig = field(default_factory=RobotConfig)
    perception: PerceptionConfig = field(default_factory=PerceptionConfig)
    voice: VoiceConfig = field(default_factory=VoiceConfig)
    modes: ModesConfig = field(default_factory=ModesConfig)
    audio: AudioConfig = field(default_factory=AudioConfig)


def load_config(path: str | Path | None = None) -> AppConfig:
    """Load configuration from a YAML file, falling back to defaults.

    If ``path`` is None or the file does not exist, returns default config.
    """
    config = AppConfig()
    if path is None:
        return config
    p = Path(path)
    if not p.exists():
        return config
    with p.open("r", encoding="utf-8") as f:
        data: dict[str, Any] = yaml.safe_load(f) or {}

    if "robot" in data:
        r = data["robot"]
        config.robot = RobotConfig(
            wheel_base_radius=r.get("wheel_base_radius", config.robot.wheel_base_radius),
            max_wheel_speed_mps=r.get("max_wheel_speed_mps", config.robot.max_wheel_speed_mps),
            max_angular_vel_rps=r.get("max_angular_vel_rps", config.robot.max_angular_vel_rps),
            wheel_angles_deg=r.get("wheel_angles_deg", config.robot.wheel_angles_deg),
            motor_driver=r.get("motor_driver", config.robot.motor_driver),
            motor_serial_port=r.get("motor_serial_port", config.robot.motor_serial_port),
            motor_serial_baud=r.get("motor_serial_baud", config.robot.motor_serial_baud),
        )
    if "perception" in data:
        p_ = data["perception"]
        config.perception = PerceptionConfig(
            camera_index=p_.get("camera_index", config.perception.camera_index),
            camera_width=p_.get("camera_width", config.perception.camera_width),
            camera_height=p_.get("camera_height", config.perception.camera_height),
            camera_fps=p_.get("camera_fps", config.perception.camera_fps),
            detector=p_.get("detector", config.perception.detector),
            min_confidence=p_.get("min_confidence", config.perception.min_confidence),
            follow_distance_m=p_.get("follow_distance_m", config.perception.follow_distance_m),
            centering_deadband=p_.get("centering_deadband", config.perception.centering_deadband),
            tof_sensor=p_.get("tof_sensor", config.perception.tof_sensor),
            tof_brake_distance_m=p_.get("tof_brake_distance_m", config.perception.tof_brake_distance_m),
        )
    if "voice" in data:
        v = data["voice"]
        config.voice = VoiceConfig(
            mic_index=v.get("mic_index", config.voice.mic_index),
            wake_word=v.get("wake_word", config.voice.wake_word),
            asr_model=v.get("asr_model", config.voice.asr_model),
            llm_model_path=v.get("llm_model_path", config.voice.llm_model_path),
            llm_ctx_size=v.get("llm_ctx_size", config.voice.llm_ctx_size),
            tts_engine=v.get("tts_engine", config.voice.tts_engine),
            tts_voice_path=v.get("tts_voice_path", config.voice.tts_voice_path),
            system_prompt=v.get("system_prompt", config.voice.system_prompt),
        )
    if "modes" in data:
        m = data["modes"]
        config.modes = ModesConfig(
            default=m.get("default", config.modes.default),
            follow_speed_mps=m.get("follow_speed_mps", config.modes.follow_speed_mps),
            wander_interval_s=m.get("wander_interval_s", config.modes.wander_interval_s),
        )
    if "audio" in data:
        a = data["audio"]
        config.audio = AudioConfig(
            output_device=a.get("output_device", config.audio.output_device),
            volume=a.get("volume", config.audio.volume),
        )
    return config
