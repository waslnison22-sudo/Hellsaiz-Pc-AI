"""Multi-engine TTS registry: SAPI5, Piper, Silero and Edge.

The assistant used to expose a single SAPI5 voice with a hard-coded name. This
module turns voice selection into data: engines are described (availability,
voices, install hint) and the chosen engine/voice is stored in
`tts_prefs.json` next to the other app data.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

PREF_FILE = "tts_prefs.json"


@dataclass(frozen=True)
class VoiceOption:
    voice_id: str
    name: str
    language: str = ""
    extra: str = ""


@dataclass(frozen=True)
class EngineInfo:
    engine_id: str
    title: str
    kind: str  # offline | online
    available: bool
    reason: str
    voices: tuple[VoiceOption, ...] = ()


def _sapi5_voices() -> tuple[VoiceOption, ...]:
    try:
        from hellsaiz_pc_ai.speech.sapi5 import Sapi5Synthesizer

        raw = Sapi5Synthesizer(voice_name="").list_voices()
    except Exception:  # noqa: BLE001 - engine availability is data, not fatal
        return ()
    return tuple(
        VoiceOption(
            voice_id=voice.id,
            name=voice.name,
            language=(voice.languages[0] if voice.languages else ""),
        )
        for voice in raw
    )


def _piper_reason(models_dir: Path | None) -> str:
    """Explain why Piper is unavailable: no models, or unreadable model files."""
    if models_dir is None:
        return "Piper: укажи папку голосов в настройках"
    try:
        models = list(models_dir.glob("*.onnx"))
    except OSError:
        models = []
    if not models:
        return "Piper: скачай голос в разделе «Голоса»"
    for model in models:
        config = Path(f"{model}.json")
        try:
            with config.open("rb") as handle:
                handle.read(1)
        except PermissionError:
            return "Piper: нет доступа к файлам голоса — перекачай голос в «Голосах»"
        except OSError:
            return "Piper: файл голоса повреждён — перекачай его в «Голосах»"
    return "Piper: голос не выбран"


def _piper_voices(models_dir: Path | None) -> tuple[VoiceOption, ...]:
    if models_dir is None:
        return ()
    try:
        from hellsaiz_pc_ai.speech.voice_library import list_installed_voices

        raw = list_installed_voices(models_dir)
    except Exception:  # noqa: BLE001
        return ()
    options = []
    for voice in raw:
        voice_id = getattr(voice, "voice_id", "")
        options.append(
            VoiceOption(
                voice_id=str(voice_id),
                name=str(getattr(voice, "name", voice_id) or voice_id),
                language=str(getattr(voice, "language", "") or ""),
                extra=str(getattr(voice, "model_path", "") or ""),
            )
        )
    return tuple(options)


SILERO_MODELS = {
    "v5_ru": ("aidar", "baya", "kseniya", "xenia", "eugene"),
}

EDGE_VOICES = (
    VoiceOption("ru-RU-SvetlanaNeural", "Svetlana (neural)", "ru-RU"),
    VoiceOption("ru-RU-DmitryNeural", "Dmitry (neural)", "ru-RU"),
)


def _has_module(name: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(name) is not None


def list_engines(models_dir: Path | None = None) -> list[EngineInfo]:
    """All known engines with availability and their voices."""
    sapi5 = _sapi5_voices()
    piper = _piper_voices(models_dir)
    silero_available = _has_module("silero")
    edge_available = _has_module("edge_tts")
    engines = [
        EngineInfo(
            engine_id="sapi5",
            title="Windows SAPI5",
            kind="offline",
            available=bool(sapi5),
            reason="" if sapi5 else "SAPI5: голоса не найдены или pyttsx3 не установлен",
            voices=sapi5,
        ),
        EngineInfo(
            engine_id="piper",
            title="Piper (локально)",
            kind="offline",
            available=bool(piper),
            reason="" if piper else _piper_reason(models_dir),
            voices=piper,
        ),
        EngineInfo(
            engine_id="silero",
            title="Silero v5 (локально)",
            kind="offline",
            available=silero_available,
            reason="" if silero_available else 'Silero: pip install -e ".[tts-silero]"',
            voices=(
                tuple(
                    VoiceOption(f"{model}:{speaker}", speaker, "ru-RU")
                    for model, speakers in SILERO_MODELS.items()
                    for speaker in speakers
                )
                if silero_available
                else ()
            ),
        ),
        EngineInfo(
            engine_id="edge",
            title="Edge TTS (онлайн)",
            kind="online",
            available=edge_available,
            reason="" if edge_available else 'Edge: pip install -e ".[tts-edge]" (нужна сеть)',
            voices=EDGE_VOICES if edge_available else (),
        ),
    ]
    return engines


def get_engine(engine_id: str, models_dir: Path | None = None) -> EngineInfo | None:
    wanted = engine_id.casefold().strip()
    for engine in list_engines(models_dir):
        if engine.engine_id == wanted:
            return engine
    return None


@dataclass(frozen=True)
class VoicePrefs:
    engine: str = "sapi5"
    voice: str = "Microsoft Irina Desktop"

    def normalised(self) -> "VoicePrefs":
        return VoicePrefs(
            engine=self.engine.casefold().strip() or "sapi5",
            voice=self.voice.strip(),
        )


def prefs_path(data_dir: Path) -> Path:
    return Path(data_dir) / PREF_FILE


def load_prefs(path: Path) -> VoicePrefs:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return VoicePrefs()
    if not isinstance(raw, dict):
        return VoicePrefs()
    return VoicePrefs(
        engine=str(raw.get("engine") or "sapi5"),
        voice=str(raw.get("voice") or ""),
    ).normalised()


def save_prefs(path: Path, prefs: VoicePrefs) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = asdict(prefs.normalised())
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def describe(prefs: VoicePrefs, models_dir: Path | None = None) -> str:
    """Human readable one-liner for settings and logs."""
    engine = get_engine(prefs.engine, models_dir)
    if engine is None:
        return f"Движок «{prefs.engine}» неизвестен"
    if not engine.available:
        return f"{engine.title}: недоступен ({engine.reason})"
    voice = next((v for v in engine.voices if v.voice_id == prefs.voice), None)
    name = voice.name if voice else (engine.voices[0].name if engine.voices else "—")
    return f"{engine.title} · {name}"


def make_speaker(prefs: VoicePrefs, models_dir: Path | None = None) -> Any:
    """Build a synthesizer (speak/stop) for the chosen engine and voice."""
    prefs = prefs.normalised()
    if prefs.engine == "sapi5":
        from hellsaiz_pc_ai.speech.sapi5 import Sapi5Synthesizer

        return Sapi5Synthesizer(voice_name=prefs.voice)
    if prefs.engine == "piper":
        if models_dir is None:
            raise ValueError("Piper требует каталог с моделями голосов")
        from hellsaiz_pc_ai.speech.piper import PiperSynthesizer
        from hellsaiz_pc_ai.speech.voice_library import list_installed_voices

        voices = list_installed_voices(models_dir)
        chosen = next(
            (v for v in voices if str(getattr(v, "voice_id", "")) == prefs.voice),
            voices[0] if voices else None,
        )
        if chosen is None:
            raise ValueError("Голоса Piper не установлены")
        return PiperSynthesizer(chosen.model_path)
    if prefs.engine == "silero":
        from hellsaiz_pc_ai.speech.silero_edge_tts import SileroSynthesizer

        return SileroSynthesizer(prefs.voice)
    if prefs.engine == "edge":
        from hellsaiz_pc_ai.speech.silero_edge_tts import EdgeSynthesizer

        return EdgeSynthesizer(prefs.voice)
    raise ValueError(f"Неизвестный движок озвучки: {prefs.engine}")


_ACTIVE_SPEAKER: object | None = None


def stop_preview() -> bool:
    """Stop the current preview when the engine supports it."""
    global _ACTIVE_SPEAKER
    speaker = _ACTIVE_SPEAKER
    _ACTIVE_SPEAKER = None
    stop = getattr(speaker, "stop", None)
    if callable(stop):
        try:
            stop()
            return True
        except Exception:  # noqa: BLE001 - stopping is best effort
            return False
    return False


def preview(text: str, prefs: VoicePrefs, models_dir: Path | None = None) -> str:
    """Speak a short phrase; returns what was used or raises a clear error."""
    global _ACTIVE_SPEAKER
    speaker = make_speaker(prefs, models_dir)
    _ACTIVE_SPEAKER = speaker
    try:
        speaker.speak(text)
    finally:
        _ACTIVE_SPEAKER = None
        stop = getattr(speaker, "stop", None)
        if callable(stop):
            try:
                stop()
            except Exception:  # noqa: BLE001
                pass
    return describe(prefs, models_dir)
