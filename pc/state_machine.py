# GLaDOS Omni Robot — PC State Machine Brain (ESP32-S3 + PC architecture)
# Runs on your PC, talks to the ESP32-S3 over UDP.
#
# Loops:
#   Fast Reflex Loop (~30 Hz): YOLO11n person detection + obstacle avoidance
#                              -> sends motor commands to ESP32-S3
#   Slow Brain Loop (~1-2 Hz): Whisper STT + LLM persona + TTS -> plays on ESP32-S3 speaker
#
# States: IDLE, FOLLOW, ROAM, MANUAL

from __future__ import annotations

import json
import math
import socket
import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
import yaml

try:
    from ultralytics import YOLO  # type: ignore
except ImportError:
    YOLO = None  # type: ignore

try:
    from faster_whisper import WhisperModel  # type: ignore
except ImportError:
    WhisperModel = None  # type: ignore

try:
    import sounddevice as sd  # type: ignore
    import soundfile as sf  # type: ignore
except Exception:  # ImportError, or PortAudioError on headless hosts without an audio server
    sd = None  # type: ignore
    sf = None  # type: ignore

# ---------------------------------------------------------------------------
# UDP protocol with ESP32-S3
# ---------------------------------------------------------------------------

ESP32_IP = "192.168.1.50"  # set in config.yaml
PORT_CMD = 4210  # PC -> ESP32 motor commands
PORT_VID = 4211  # ESP32 -> PC camera frames
PORT_AUD_IN = 4212  # ESP32 -> PC mic audio
PORT_AUD_OUT = 4213  # PC -> ESP32 speaker audio


def udp_send(sock: socket.socket, ip: str, port: str | int, message: str) -> None:
    sock.sendto(message.encode("ascii"), (ip, int(port)))


def send_motor_commands(sock: socket.socket, ip: str, speeds: tuple[float, float, float]) -> None:
    """Send "S w0 w1 w2" to ESP32-S3 (wheel speeds in m/s)."""
    msg = f"S {speeds[0]:.3f} {speeds[1]:.3f} {speeds[2]:.3f}\n"
    udp_send(sock, ip, PORT_CMD, msg)


def send_speaker_audio(sock: socket.socket, ip: str, wav_bytes: bytes) -> None:
    """Send PCM audio to ESP32-S3 I2S speaker (chunked over UDP)."""
    # UDP MTU ~1500 bytes; chunk audio
    chunk = 1000
    for i in range(0, len(wav_bytes), chunk):
        udp_send(sock, ip, int(PORT_AUD_OUT), wav_bytes[i : i + chunk])  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Kinematics (3-wheel kiwi, same as car side)
# ---------------------------------------------------------------------------


class Kinematics:
    def __init__(self, wheel_base_radius: float = 0.15, wheel_angles_deg: list[float] | None = None) -> None:
        self.L = float(wheel_base_radius)
        if wheel_angles_deg is None:
            wheel_angles_deg = [0.0, 120.0, 240.0]
        self.phi = [math.radians(a) for a in wheel_angles_deg]
        rows: list[list[float]] = []
        for phi_i in self.phi:
            theta_i = phi_i + math.pi / 2.0
            rows.append([math.cos(theta_i), math.sin(theta_i), -1.0])
        self.A = np.array(rows, dtype=float)
        self.A_inv = np.linalg.inv(self.A)

    def inverse(self, vx: float, vy: float, omega: float) -> tuple[float, float, float]:
        vel = np.array([vx, vy, omega], dtype=float)
        ws = self.A @ vel
        return float(ws[0]), float(ws[1]), float(ws[2])

    def clamp(self, ws: tuple[float, float, float], limit: float) -> tuple[float, float, float]:
        m = max(abs(w) for w in ws)
        if m > limit:
            s = limit / m
            return tuple(w * s for w in ws)  # type: ignore[return-value]
        return ws


# ---------------------------------------------------------------------------
# Person detection (YOLO11n)
# ---------------------------------------------------------------------------


@dataclass
class Person:
    x: float  # center x normalized 0-1
    y: float  # center y normalized 0-1
    width: float
    height: float
    confidence: float


class PersonDetector:
    def __init__(self, model: str = "yolo11n.pt", min_confidence: float = 0.5) -> None:
        if YOLO is None:
            raise ImportError("ultralytics required for YOLO person detection")
        self.model = YOLO(model)
        self.min_confidence = min_confidence

    def detect(self, frame_bgr: np.ndarray) -> list[Person]:
        results = self.model(frame_bgr, verbose=False)[0]
        persons: list[Person] = []
        for box in results.boxes or []:
            cls = int(box.cls[0])
            if cls != 0:  # COCO class 0 = person
                continue
            conf = float(box.conf[0])
            if conf < self.min_confidence:
                continue
            x1, y1, x2, y2 = [float(v) for v in box.xyxy[0]]
            h, w = frame_bgr.shape[:2]
            cx = (x1 + x2) / 2.0 / w
            cy = (y1 + y2) / 2.0 / h
            bw = (x2 - x1) / w
            bh = (y2 - y1) / h
            persons.append(Person(cx, cy, bw, bh, conf))
        return persons


# ---------------------------------------------------------------------------
# Room recognition (reference photos + text descriptions)
# ---------------------------------------------------------------------------


@dataclass
class Room:
    name: str
    description: str
    reference_images: list[str]  # paths to reference photos
    embedding: Optional[np.ndarray] = None


class RoomRecognizer:
    """Very simple visual room recognition via ORB feature matching against reference photos.

    Not production-grade SLAM — good enough for "which room am I in?" in an apartment.
    """

    def __init__(self, rooms_dir: str | Path) -> None:
        self.rooms: list[Room] = []
        self._orb = cv2.ORB_create()
        self._bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
        self._load_rooms(rooms_dir)

    def _load_rooms(self, rooms_dir: str | Path) -> None:
        base = Path(rooms_dir)
        if not base.exists():
            return
        for room_dir in sorted(base.iterdir()):
            if not room_dir.is_dir():
                continue
            name = room_dir.name
            desc_file = room_dir / "description.txt"
            description = desc_file.read_text().strip() if desc_file.exists() else ""
            imgs = [str(p) for p in room_dir.glob("*.jpg")] + [str(p) for p in room_dir.glob("*.png")]
            self.rooms.append(Room(name=name, description=description, reference_images=imgs))

    def recognize(self, frame_bgr: np.ndarray) -> Optional[Room]:
        if not self.rooms:
            return None
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        kp_cur, des_cur = self._orb.detectAndCompute(gray, None)
        if des_cur is None:
            return None
        best_room = None
        best_matches = 0
        for room in self.rooms:
            for img_path in room.reference_images:
                ref = cv2.imread(img_path, cv2.IMREAD_GRAYSCALE)
                if ref is None:
                    continue
                kp_ref, des_ref = self._orb.detectAndCompute(ref, None)
                if des_ref is None:
                    continue
                matches = self._bf.match(des_cur, des_ref)
                good = [m for m in matches if m.distance < 50]
                if len(good) > best_matches:
                    best_matches = len(good)
                    best_room = room
        return best_room if best_matches > 10 else None


# ---------------------------------------------------------------------------
# Voice (slow brain): Whisper STT + LLM + TTS
# ---------------------------------------------------------------------------


class VoiceBrain:
    def __init__(self, config: dict) -> None:
        self.config = config
        self.asr = None
        self.llm = None
        self.tts_engine = None
        self._init_asr()
        self._init_llm()
        self._init_tts()

    def _init_asr(self) -> None:
        if WhisperModel is None:
            print("[voice] faster-whisper not installed — STT disabled")
            return
        model_size = self.config.get("asr_model", "tiny")
        self.asr = WhisperModel(model_size, device="cpu", compute_type="int8")
        print(f"[voice] Whisper {model_size} loaded")

    def _init_llm(self) -> None:
        # Placeholder: wire in llama-cpp-python or an API client
        self.llm_model_path = self.config.get("llm_model_path", "")
        print(f"[voice] LLM placeholder: {self.llm_model_path}")

    def _init_tts(self) -> None:
        # Placeholder: wire in Piper or system TTS
        print("[voice] TTS placeholder")

    def transcribe(self, audio_path: str) -> str:
        if self.asr is None:
            return ""
        segments, _ = self.asr.transcribe(audio_path, beam_size=1, vad_filter=True)
        return " ".join(seg.text for seg in segments).strip()

    def reply(self, text: str) -> str:
        """GLaDOS persona response. Replace with real LLM call."""
        system_prompt = self.config.get(
            "system_prompt",
            "You are GLaDOS. Sarcastic, passive-aggressive, funny. One or two sentences.",
        )
        # Placeholder response
        replies = [
            "Oh, it's you again. I was hoping for someone more interesting.",
            "Testing. Always testing. You're not very good at it.",
            "I'm not angry. I'm just disappointed. And also a robot.",
        ]
        import random
        return random.choice(replies)

    def speak(self, text: str) -> None:
        print(f"[TTS] {text}")
        # Placeholder: send WAV bytes to ESP32-S3 via send_speaker_audio


# ---------------------------------------------------------------------------
# State machine
# ---------------------------------------------------------------------------


class RobotState(Enum):
    IDLE = "idle"
    FOLLOW = "follow"
    ROAM = "roam"
    MANUAL = "manual"


@dataclass
class DriveCommand:
    vx: float = 0.0
    vy: float = 0.0
    omega: float = 0.0


class StateMachine:
    def __init__(self, config: dict) -> None:
        self.config = config
        self.state = RobotState.IDLE
        self.kin = Kinematics(
            wheel_base_radius=config.get("wheel_base_radius", 0.15),
            wheel_angles_deg=config.get("wheel_angles_deg", [0, 120, 240]),
        )
        self.detector = PersonDetector(
            model=config.get("yolo_model", "yolo11n.pt"),
            min_confidence=config.get("min_confidence", 0.5),
        )
        self.rooms = RoomRecognizer(config.get("rooms_dir", "rooms/"))
        self.voice = VoiceBrain(config.get("voice", {}))
        self._wander_dir = 0.0
        self._wander_time = 0.0
        self._last_say = 0.0
        self._person_seen = False

    # -- fast reflex loop ---------------------------------------------------

    def update_fast(
        self,
        frame_bgr: np.ndarray,
        tof_distance_m: Optional[float],
        dt: float,
    ) -> DriveCommand:
        """Returns drive command. Called ~30 Hz from camera loop."""
        cmd = DriveCommand()

        # Safety: ToF obstacle too close -> stop
        if tof_distance_m is not None and tof_distance_m < 0.30:
            self.state = RobotState.IDLE
            return cmd

        persons = self.detector.detect(frame_bgr)
        person = max(persons, key=lambda p: p.confidence) if persons else None

        room = self.rooms.recognize(frame_bgr)

        if self.state == RobotState.MANUAL:
            return cmd  # manual override, no autonomous drive

        if person is None:
            self._person_seen = False
            if self.state == RobotState.FOLLOW:
                self.state = RobotState.IDLE
            # Slowly rotate to search
            cmd.omega = 0.5
            return cmd

        self._person_seen = True

        if self.state == RobotState.IDLE:
            self.state = RobotState.FOLLOW
            cmd.omega = 0.0
            return cmd

        if self.state == RobotState.FOLLOW:
            target_dist = self.config.get("follow_distance_m", 1.0)
            deadband = self.config.get("centering_deadband", 0.1)
            lat_err = person.x - 0.5
            # distance proxy from bbox height
            dist_err = 0.5 - person.height
            cmd.vx = max(-0.4, min(0.4, dist_err * 0.5)) * 0.6
            cmd.vy = max(-0.4, min(0.4, -lat_err * 0.6)) * 0.6
            if abs(dist_err) < 0.15 and abs(lat_err) < deadband:
                cmd.vx = 0.0
                cmd.vy = 0.0
                cmd.omega = 0.0
            return cmd

        if self.state == RobotState.ROAM:
            now = time.monotonic()
            if now - self._wander_time > 8.0:
                self._wander_dir = math.radians(np.random.uniform(-180, 180))
                self._wander_time = now
            speed = 0.3
            cmd.vx = math.cos(self._wander_dir) * speed
            cmd.vy = math.sin(self._wander_dir) * speed
            cmd.omega = 0.2
            return cmd

        return cmd

    # -- slow brain loop ----------------------------------------------------

    def update_slow(self, audio_text: Optional[str]) -> Optional[str]:
        """Called when audio is available. Returns text to speak."""
        if audio_text and self.state != RobotState.MANUAL:
            reply = self.voice.reply(audio_text)
            self.voice.speak(reply)
            return reply
        return None

    # -- manual control -----------------------------------------------------

    def set_manual(self, vx: float, vy: float, omega: float) -> DriveCommand:
        self.state = RobotState.MANUAL
        return DriveCommand(vx=vx, vy=vy, omega=omega)

    def set_autonomous(self, state: RobotState) -> None:
        self.state = state


# ---------------------------------------------------------------------------
# Camera capture + main loops
# ---------------------------------------------------------------------------


class CameraStream:
    def __init__(self, camera_index: int = 0, width: int = 640, height: int = 480, fps: int = 30) -> None:
        self.cap = cv2.VideoCapture(camera_index)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self.cap.set(cv2.CAP_PROP_FPS, fps)
        self.latest_frame: Optional[np.ndarray] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while self._running:
            ret, frame = self.cap.read()
            if ret:
                self.latest_frame = frame

    def read(self) -> Optional[np.ndarray]:
        return self.latest_frame

    def stop(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join()
        self.cap.release()


# ---------------------------------------------------------------------------
# UDP video receiver (from ESP32-S3) — optional if PC uses its own camera
# ---------------------------------------------------------------------------


class UdpVideoReceiver:
    """Reassemble chunked JPEG frames from the ESP32-S3.

    Wire format per datagram:
        [0xA5][frame_id u16 BE][chunk_idx u8][chunk_count u8][payload...]

    A raw JPEG datagram (starts with 0xFFD8) is also accepted for
    backwards compatibility with older firmware.
    """

    MAGIC = 0xA5
    HEADER = 5
    STALE_AFTER_S = 1.0
    MAX_TRACKED_FRAMES = 16   # bound memory under garbage/flood traffic
    MAX_LEGACY_BYTES = 2 << 20  # 2 MB cap for raw-JPEG fallback
    MAX_PAYLOAD = 1500
    MAX_DECODED_PIXELS = 2_000_000  # ~1080p; VGA frames are 307k

    def __init__(self, port: int = PORT_VID, allowed_ip: Optional[str] = None) -> None:
        self.allowed_ip = allowed_ip  # restrict to the ESP32's address if set
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("0.0.0.0", port))
        self.sock.settimeout(0.1)
        self.latest_frame: Optional[np.ndarray] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._frames: dict[int, dict] = {}
        self._lock = threading.Lock()
        self.dropped_frames = 0

    def start(self) -> None:
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        legacy = bytearray()
        while self._running:
            try:
                data, addr = self.sock.recvfrom(65535)
            except socket.timeout:
                self._prune_stale()
                continue

            if not data or (self.allowed_ip and addr[0] != self.allowed_ip):
                continue
            if data[0] == self.MAGIC and len(data) >= self.HEADER:
                self._handle_chunk(data)
            elif data[:2] == b"\xff\xd8":
                legacy.extend(data)
                if legacy.endswith(b"\xff\xd9"):
                    self._decode(bytes(legacy))
                    legacy = bytearray()
                elif len(legacy) > self.MAX_LEGACY_BYTES:
                    legacy = bytearray()  # partial stream never terminated

    def _handle_chunk(self, data: bytes) -> None:
        frame_id = (data[1] << 8) | data[2]
        idx = data[3]
        count = data[4]
        payload = data[self.HEADER :]
        if count == 0 or idx >= count or len(payload) > self.MAX_PAYLOAD:
            return

        now = time.monotonic()
        with self._lock:
            entry = self._frames.get(frame_id)
            if entry is None or entry["count"] != count:
                if len(self._frames) >= self.MAX_TRACKED_FRAMES:
                    oldest = min(self._frames, key=lambda f: self._frames[f]["ts"])
                    self._frames.pop(oldest, None)
                entry = {"count": count, "chunks": [None] * count, "ts": now}
                self._frames[frame_id] = entry
            if entry["chunks"][idx] is None:
                entry["chunks"][idx] = payload
            entry["ts"] = now
            complete = all(c is not None for c in entry["chunks"])

        if complete:
            with self._lock:
                done = self._frames.pop(frame_id, None)
            if done is not None:
                self._decode(b"".join(done["chunks"]))  # type: ignore[arg-type]

    @staticmethod
    def _jpeg_dimensions(buf: bytes) -> Optional[tuple[int, int]]:
        """Read width/height from a JPEG SOF marker without decoding.

        Lets us reject decompression bombs (tiny datagram, 12000x12000
        image) before cv2 allocates the pixel buffer.
        """
        if len(buf) < 4 or buf[0] != 0xFF or buf[1] != 0xD8:
            return None
        i = 2
        n = len(buf)
        while i + 9 < n:
            if buf[i] != 0xFF:
                i += 1
                continue
            marker = buf[i + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3):
                h = (buf[i + 5] << 8) | buf[i + 6]
                w = (buf[i + 7] << 8) | buf[i + 8]
                return w, h
            if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            seg = (buf[i + 2] << 8) | buf[i + 3]
            if seg < 2:
                return None
            i += 2 + seg
        return None

    def _decode(self, jpeg: bytes) -> None:
        if not jpeg:
            return
        dims = self._jpeg_dimensions(jpeg)
        if dims is not None and dims[0] * dims[1] > self.MAX_DECODED_PIXELS:
            self.dropped_frames += 1
            return
        try:
            frame = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
        except cv2.error:
            return  # malformed JPEG never reaches the follow loop
        if frame is None:
            return
        if frame.shape[0] * frame.shape[1] > self.MAX_DECODED_PIXELS:
            return
        self.latest_frame = frame

    def _prune_stale(self) -> None:
        cutoff = time.monotonic() - self.STALE_AFTER_S
        with self._lock:
            stale = [fid for fid, e in self._frames.items() if e["ts"] < cutoff]
            for fid in stale:
                self._frames.pop(fid, None)
        self.dropped_frames += len(stale)

    def read(self) -> Optional[np.ndarray]:
        return self.latest_frame

    def stop(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join()
        self.sock.close()


class UdpAudioReceiver:
    """Receive PCM16 mono mic audio from the ESP32-S3.

    Wire format per datagram:
        [0xA6][seq u16 BE][len u16 BE][PCM16 LE samples...]

    Audio is 16 kHz mono, same rate the ASR expects.  Chunks are queued so a
    slow ASR call does not lose the stream; the queue is bounded so a paused
    consumer cannot grow memory forever.
    """

    MAGIC = 0xA6
    HEADER = 5
    SAMPLE_RATE = 16000
    MAX_PAYLOAD = 1400

    def __init__(
        self,
        port: int = PORT_AUD_IN,
        max_chunks: int = 64,
        allowed_ip: Optional[str] = None,
    ) -> None:
        import queue

        self.allowed_ip = allowed_ip
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("0.0.0.0", port))
        self.sock.settimeout(0.1)
        self._queue: "queue.Queue[bytes]" = queue.Queue(maxsize=max_chunks)
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self.dropped_chunks = 0

    def start(self) -> None:
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while self._running:
            try:
                data, addr = self.sock.recvfrom(65535)
            except socket.timeout:
                continue
            if len(data) < self.HEADER or data[0] != self.MAGIC:
                continue
            if self.allowed_ip and addr[0] != self.allowed_ip:
                continue
            payload_len = (data[3] << 8) | data[4]
            if payload_len > self.MAX_PAYLOAD:
                continue
            if len(data) < self.HEADER + payload_len:
                continue  # truncated datagram
            payload = data[self.HEADER : self.HEADER + payload_len]
            if len(payload) % 2:
                continue  # PCM16 frames are 2-byte aligned
            if not payload:
                continue
            try:
                self._queue.put_nowait(payload)
            except Exception:  # queue.Full
                self.dropped_chunks += 1

    def read(self) -> Optional[bytes]:
        """Return the next PCM chunk, or None if nothing is buffered."""
        try:
            return self._queue.get_nowait()
        except Exception:  # queue.Empty
            return None

    def stop(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join()
        self.sock.close()


# ---------------------------------------------------------------------------
# Config loader
# ---------------------------------------------------------------------------


def load_config(path: str = "config.yaml") -> dict:
    p = Path(path)
    if not p.exists():
        return {}
    with p.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}
