"""Text-to-speech backends.

- ``PiperTts`` — Piper TTS (fast, local, onnx)
- ``DnhkngTts`` — placeholder for the dnhkng/GLaDOS voice style
"""

from __future__ import annotations

import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Utterance:
    text: str
    voice_path: str | None = None


class TtsEngine:
    """Abstract TTS engine."""

    def speak(self, text: str, voice_path: str | None = None) -> None:
        raise NotImplementedError

    def close(self) -> None:
        pass


class PiperTts(TtsEngine):
    """Piper TTS — fast neural TTS that runs well on the PC."""

    def __init__(self, voice_path: str | None = None, output_device: str = "default") -> None:
        self._voice_path = voice_path
        self._output_device = output_device
        try:
            import sounddevice as sd  # type: ignore
            import soundfile as sf  # type: ignore
        except ImportError as exc:
            raise RuntimeError("sounddevice and soundfile required for PiperTts") from exc
        self._sd = sd
        self._sf = sf
        try:
            from piper import PiperVoice  # type: ignore
        except ImportError as exc:
            raise RuntimeError("piper-tts required for PiperTts") from exc
        self._PiperVoice = PiperVoice
        self._voice = None
        if voice_path:
            self._load_voice(voice_path)

    def _load_voice(self, voice_path: str) -> None:
        self._voice = self._PiperVoice.load(voice_path)

    def speak(self, text: str, voice_path: str | None = None) -> None:
        vp = voice_path or self._voice_path
        if not vp:
            raise ValueError("No Piper voice model configured")
        if self._voice is None or vp != self._voice_path:
            self._load_voice(vp)
            self._voice_path = vp

        # Synthesize to a WAV in memory, then play
        import io

        wav_buffer = io.BytesIO()
        self._voice.synthesize_wav(text, wav_buffer)
        wav_buffer.seek(0)
        data, sr = self._sf.read(wav_buffer)
        self._sd.default.device = self._output_device
        self._sd.play(data, sr)
        self._sd.wait()

    def close(self) -> None:
        try:
            self._sd.stop()
        except Exception:  # noqa: BLE001
            pass


class DnhkngTts(TtsEngine):
    """Placeholder for the dnhkng/GLaDOS-style voice synthesis.

    The dnhkng/GLaDOS repo uses a custom voice pipeline.  Wire that in here
    once you've ported/adapted it to this project.
    """

    def __init__(self, voice_path: str | None = None) -> None:
        self._voice_path = voice_path

    def speak(self, text: str, voice_path: str | None = None) -> None:
        print(f"[TTS-STUB] GLaDOS voice would say: {text}")

    def close(self) -> None:
        pass
