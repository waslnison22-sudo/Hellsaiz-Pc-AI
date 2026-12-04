"""Silero and Edge TTS adapters used by the multi-engine registry.

Both are optional: the app stays fully functional with SAPI5/Piper, and these
modules report a clear error when their dependency is missing.
"""

from __future__ import annotations

import tempfile
import threading
import wave
from pathlib import Path


class TtsEngineError(RuntimeError):
    """A readable TTS failure (dependency missing, network, bad voice)."""


class SileroSynthesizer:
    """Offline Silero v5 (ru) adapter; plays through the system WAV player."""

    _lock = threading.RLock()
    _model_cache: dict[str, object] = {}

    def __init__(self, voice: str = "v5_ru:aidar") -> None:
        self.voice = voice.strip() or "v5_ru:aidar"
        self._stopped = False

    @property
    def model_and_speaker(self) -> tuple[str, str]:
        if ":" in self.voice:
            model, speaker = self.voice.split(":", 1)
            return model, speaker
        return "v5_ru", self.voice

    def _model(self, model_id: str):
        try:
            import torch
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise TtsEngineError(
                'Silero требует torch: pip install -e ".[tts-silero]"'
            ) from exc
        with self._lock:
            cached = self._model_cache.get(model_id)
            if cached is not None:
                return cached
            try:
                model, _example = torch.hub.load(
                    repo_or_dir="snakers4/silero-models",
                    model="silero_tts",
                    language="ru",
                    speaker=model_id,
                    trust_repo=True,
                )
            except Exception as exc:  # noqa: BLE001 - network/cache failures
                raise TtsEngineError(f"Silero: не удалось загрузить модель ({exc})") from exc
            self._model_cache[model_id] = model
            return model

    def speak(self, text: str) -> None:
        text = text.strip()
        if not text:
            return
        model_id, speaker = self.model_and_speaker
        model = self._model(model_id)
        self._stopped = False
        try:
            audio = model.apply_tts(
                text=text[:1000], speaker=speaker, sample_rate=48000
            )
        except Exception as exc:  # noqa: BLE001
            raise TtsEngineError(f"Silero: синтез не удался ({exc})") from exc
        if self._stopped:
            return
        self._play(audio)

    def _play(self, audio) -> None:  # pragma: no cover - needs audio device
        import numpy as np

        samples = audio.detach().cpu().numpy()
        pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("int16")
        target = Path(tempfile.gettempdir()) / "hellsaiz-silero.wav"
        with wave.open(str(target), "wb") as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(48000)
            stream.writeframes(pcm.tobytes())
        try:
            import winsound

            winsound.PlaySound(str(target), winsound.SND_FILENAME)
        finally:
            target.unlink(missing_ok=True)

    def stop(self) -> None:
        self._stopped = True
        try:
            import winsound

            winsound.PlaySound(None, winsound.SND_PURGE)
        except Exception:  # noqa: BLE001
            pass


class EdgeSynthesizer:
    """Online Microsoft Edge TTS: natural voices, requires the network."""

    def __init__(self, voice: str = "ru-RU-SvetlanaNeural") -> None:
        self.voice = voice.strip() or "ru-RU-SvetlanaNeural"
        self._stopped = False

    def _import(self):
        try:
            import edge_tts
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise TtsEngineError(
                'Edge TTS требует пакет: pip install -e ".[tts-edge]"'
            ) from exc
        return edge_tts

    def speak(self, text: str) -> None:
        text = text.strip()
        if not text:
            return
        edge_tts = self._import()
        target = Path(tempfile.gettempdir()) / "hellsaiz-edge.mp3"
        self._stopped = False
        try:
            import asyncio

            asyncio.run(edge_tts.Communicate(text[:1000], self.voice).save(str(target)))
        except Exception as exc:  # noqa: BLE001 - network failures happen
            raise TtsEngineError(f"Edge TTS: не удалось синтезировать ({exc})") from exc
        if self._stopped:
            target.unlink(missing_ok=True)
            return
        try:
            import winsound

            if target.suffix == ".mp3":
                # winsound plays WAV only; fall back to the default MP3 handler.
                import os

                os.startfile(str(target))  # noqa: S606 - local temp file
            else:
                winsound.PlaySound(str(target), winsound.SND_FILENAME)
        except OSError as exc:  # pragma: no cover - playback environment
            raise TtsEngineError(f"Edge TTS: не удалось воспроизвести ({exc})") from exc

    def stop(self) -> None:
        self._stopped = True
