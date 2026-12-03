"""GLaDOS persona wrapper around a quantized LLM.

Uses llama.cpp (llama-cpp-python) to run a small quantized model on the PC.
The persona prompt makes the LLM sound like GLaDOS.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class PersonaResponse:
    text: str
    tokens_per_second: float | None = None


class Persona:
    """Abstract persona / LLM wrapper."""

    def say(self, prompt: str) -> PersonaResponse:
        raise NotImplementedError

    def close(self) -> None:
        pass


class GLaDosPersona(Persona):
    """GLaDOS persona backed by a quantized LLM via llama.cpp."""

    def __init__(
        self,
        model_path: str = "models/glados-2b.q4_0.gguf",
        ctx_size: int = 2048,
        system_prompt: str | None = None,
        n_threads: int = 4,
    ) -> None:
        try:
            from llama_cpp import Llama  # type: ignore
        except ImportError as exc:
            raise RuntimeError("llama-cpp-python required for GLaDosPersona") from exc
        self._llm = Llama(
            model_path=model_path,
            n_ctx=ctx_size,
            n_threads=n_threads,
            verbose=False,
        )
        self._system_prompt = system_prompt or (
            "You are GLaDOS. You are sarcastic, passive-aggressive, and "
            "slightly cruel but funny. Keep responses short (one or two "
            "sentences). You are talking to someone you are testing. Be witty, "
            "not mean."
        )

    def say(self, prompt: str) -> PersonaResponse:
        import time

        full_prompt = (
            f"system\n{self._system_prompt}\nuser\n{prompt}\nassistant\n"
        )
        start = time.perf_counter()
        result = self._llm(
            full_prompt,
            max_tokens=128,
            temperature=0.8,
            stop=["\nuser", "\nsystem", "\nassistant"],
        )
        elapsed = time.perf_counter() - start
        text = result["choices"][0]["text"].strip()
        tps = result.get("usage", {}).get("completion_tokens", 0) / elapsed if elapsed > 0 else None
        return PersonaResponse(text=text, tokens_per_second=tps)

    def close(self) -> None:
        pass
