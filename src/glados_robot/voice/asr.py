"""Automatic speech recognition backends.

- ``WhisperAsr`` — faster-whisper (tiny/base/small), runs on Pi CPU
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Transcription:
    text: str
    language: str | None = None
    confidence: float | None = None


class AsrEngine:
    """Abstract ASR engine."""

    def transcribe(self, audio_path: str) -> Transcription:
        raise NotImplementedError

    def close(self) -> None:
        pass


class WhisperAsr(AsrEngine):
    """faster-whisper ASR.  Tiny model runs in near-real-time on the PC."""

    def __init__(self, model_size: str = "tiny", device: str = "cpu") -> None:
        try:
            from faster_whisper import WhisperModel  # type: ignore
        except ImportError as exc:
            raise RuntimeError("faster-whisper required for WhisperAsr") from exc
        self._model = WhisperModel(model_size, device=device, compute_type="int8")
        self._model_size = model_size

    def transcribe(self, audio_path: str) -> Transcription:
        segments, info = self._model.transcribe(audio_path, beam_size=1, vad_filter=True)
        text = " ".join(seg.text for seg in segments).strip()
        return Transcription(text=text, language=info.language, confidence=None)

    def close(self) -> None:
        pass
