"""Local zero-shot voice cloning Text-to-Speech powered by k2-fsa/OmniVoice."""

from __future__ import annotations

import hashlib
import logging
import os
import re
import threading
import time
from pathlib import Path
from typing import Any

from app.core.config import get_settings

logger = logging.getLogger("voice2fix.tts")

_MODEL_LOCK = threading.Lock()
_SYNTH_LOCK = threading.Lock()
_INFLIGHT_LOCK = threading.Lock()
_INFLIGHT_KEYS: set[str] = set()
_CACHED_MODEL: Any = None
_CACHED_PROMPT: Any = None
_CACHED_KEY: str | None = None

_CACHE_FILENAME_RE = re.compile(r"^[a-f0-9]{16,64}(?:\.wav)?$")
_LANG_MAP = {
    "en": "en",
    "english": "en",
    "hi": "hi",
    "hindi": "hi",
    "mr": "mr",
    "marathi": "mr",
}


class TTSUnavailableError(RuntimeError):
    """Raised when OmniVoice TTS is disabled, missing model weights, or unconfigured."""


class TTSValidationError(ValueError):
    """Raised when TTS request parameters or cache identifiers are invalid."""


def normalize_tts_language(language: str | None) -> str:
    """Normalize EN/HI/MR locale tags cleanly into OmniVoice ISO language IDs."""
    if not language:
        return "en"
    raw = language.strip().lower().split("-")[0].split("_")[0]
    return _LANG_MAP.get(raw, "en")


def _ensure_reference_wav() -> Path:
    """Resolve the operator-provided voice reference without guessing a local file."""
    settings = get_settings()
    target = Path(settings.omnivoice_ref_audio_path)
    if target.is_file() and target.stat().st_size > 1024:
        return target
    raise TTSUnavailableError(
        f"OmniVoice reference audio is not configured or readable at '{target}'."
    )


def _is_local_model_ready(local_dir: Path) -> bool:
    """Return True only when all OmniVoice safetensors weights & tokenizer finished downloading."""
    main_weights = local_dir / "model.safetensors"
    tok_weights = local_dir / "audio_tokenizer" / "model.safetensors"
    tokenizer_json = local_dir / "tokenizer.json"
    return (
        main_weights.is_file()
        and main_weights.stat().st_size >= 2_400_000_000
        and tok_weights.is_file()
        and tok_weights.stat().st_size >= 800_000_000
        and tokenizer_json.is_file()
    )


def _resolve_model_source() -> str:
    """Prefer local downloaded OmniVoice directory before remote HuggingFace repo ID."""
    settings = get_settings()
    if not settings.omnivoice_ref_text.strip():
        raise TTSUnavailableError("Set OMNIVOICE_REF_TEXT for the configured voice reference audio.")
    local_dir = Path(settings.omnivoice_model_path)
    if _is_local_model_ready(local_dir):
        return str(local_dir)
    if local_dir.is_dir():
        raise TTSUnavailableError("OmniVoice local model weights are still downloading.")
    if settings.app_env == "test":
        raise TTSUnavailableError("OmniVoice local model files are not present in test mode.")
    return "k2-fsa/OmniVoice"


def _load_omnivoice_and_prompt() -> tuple[Any, Any]:
    """Thread-safe lazy singleton loader for OmniVoice and the cached reference voice prompt."""
    global _CACHED_MODEL, _CACHED_PROMPT, _CACHED_KEY
    settings = get_settings()
    if not settings.omnivoice_enabled:
        raise TTSUnavailableError("OmniVoice TTS is disabled by configuration.")
    if settings.app_env == "test" and os.environ.get("ALLOW_LIVE_TTS_IN_TESTS") != "1":
        raise TTSUnavailableError("OmniVoice live synthesis is skipped in unit tests.")

    model_src = _resolve_model_source()
    ref_wav = _ensure_reference_wav()
    cache_signature = f"{model_src}|{ref_wav.resolve()}|{ref_wav.stat().st_mtime_ns}"

    if _CACHED_MODEL is not None and _CACHED_PROMPT is not None and _CACHED_KEY == cache_signature:
        return _CACHED_MODEL, _CACHED_PROMPT

    with _MODEL_LOCK:
        if (
            _CACHED_MODEL is not None
            and _CACHED_PROMPT is not None
            and _CACHED_KEY == cache_signature
        ):
            return _CACHED_MODEL, _CACHED_PROMPT

        os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
        os.environ["USE_HUB_KERNELS"] = "0"
        try:
            import torch
            from omnivoice import OmniVoice, VoiceClonePrompt
            from transformers import HiggsAudioV2TokenizerModel
        except Exception as exc:
            raise TTSUnavailableError(f"OmniVoice runtime unavailable: {exc}") from exc

        t0 = time.perf_counter()
        logger.info("Loading OmniVoice model from '%s' on %s...", model_src, settings.omnivoice_device)
        if not str(settings.omnivoice_device).startswith("cuda"):
            try:
                torch.set_num_threads(min(8, os.cpu_count() or 4))
            except Exception:
                pass
        dtype = torch.float16 if str(settings.omnivoice_device).startswith("cuda") else torch.float32
        _orig_tok_loader = HiggsAudioV2TokenizerModel.from_pretrained.__func__

        @classmethod  # type: ignore[misc]
        def _tok_load_no_kernels(cls, *args: Any, **kwargs: Any) -> Any:
            kwargs.setdefault("use_kernels", False)
            return _orig_tok_loader(cls, *args, **kwargs)

        HiggsAudioV2TokenizerModel.from_pretrained = _tok_load_no_kernels  # type: ignore[method-assign]
        try:
            model = OmniVoice.from_pretrained(
                model_src,
                device_map=settings.omnivoice_device,
                dtype=dtype,
                load_asr=False,
                use_kernels=False,
            )
        finally:
            HiggsAudioV2TokenizerModel.from_pretrained = classmethod(_orig_tok_loader)  # type: ignore[method-assign]

        prompt_path = Path(settings.omnivoice_prompt_cache_path)
        if prompt_path.is_file() and prompt_path.stat().st_size > 256:
            prompt = VoiceClonePrompt.load(str(prompt_path), map_location="cpu")
        else:
            prompt_path.parent.mkdir(parents=True, exist_ok=True)
            prompt = model.create_voice_clone_prompt(
                ref_audio=str(ref_wav),
                ref_text=settings.omnivoice_ref_text,
            )
            prompt.save(str(prompt_path))

        _CACHED_MODEL = model
        _CACHED_PROMPT = prompt
        _CACHED_KEY = cache_signature
        logger.info("OmniVoice ready in %.2fs (sr=%s)", time.perf_counter() - t0, model.sampling_rate)
        return _CACHED_MODEL, _CACHED_PROMPT


def _spawn_background_synth(clean: str, norm_lang: str, clamped_speed: float, cache_key: str) -> None:
    """Warm OmniVoice WAV cache asynchronously so live turns never stall on CPU synthesis."""
    with _INFLIGHT_LOCK:
        if cache_key in _INFLIGHT_KEYS:
            return
        _INFLIGHT_KEYS.add(cache_key)

    def _worker() -> None:
        try:
            synthesize_speech(
                clean,
                language=norm_lang,
                speed=clamped_speed,
                mode="blocking",
            )
        except Exception as exc:
            logger.debug("Background OmniVoice synth failed for %s: %s", cache_key, exc)
        finally:
            with _INFLIGHT_LOCK:
                _INFLIGHT_KEYS.discard(cache_key)

    threading.Thread(target=_worker, daemon=True, name=f"omnivoice-bg-{cache_key[:8]}").start()


def synthesize_speech(
    text: str,
    *,
    language: str | None = None,
    speed: float = 1.0,
    mode: str = "blocking",
) -> dict[str, Any]:
    """Generate (or return cached) WAV audio cloned from the configured reference recording."""
    clean = " ".join((text or "").strip().split())
    if not clean:
        raise TTSValidationError("Text must not be empty.")
    if len(clean) > 800:
        clean = clean[:800].rsplit(" ", 1)[0] or clean[:800]

    norm_lang = normalize_tts_language(language)
    clamped_speed = max(0.7, min(1.4, float(speed or 1.0)))
    settings = get_settings()
    if not settings.omnivoice_enabled:
        raise TTSUnavailableError("OmniVoice TTS is disabled by configuration.")
    ref_wav = _ensure_reference_wav()

    key_input = (
        f"v1|{norm_lang}|{clamped_speed:.2f}|{settings.omnivoice_num_step}|"
        f"{ref_wav.stat().st_mtime_ns}|{clean}"
    )
    cache_key = hashlib.sha256(key_input.encode("utf-8")).hexdigest()[:24]
    out_dir = Path(settings.tts_cache_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    wav_path = out_dir / f"{cache_key}.wav"

    if wav_path.is_file() and wav_path.stat().st_size > 44:
        import soundfile as sf

        info = sf.info(str(wav_path))
        return {
            "cache_key": cache_key,
            "audio_url": f"/api/tts/audio/{cache_key}.wav",
            "language": norm_lang,
            "provider": "omnivoice",
            "sample_rate": int(info.samplerate),
            "duration_sec": round(float(info.duration), 2),
            "cached": True,
            "pending": False,
            "latency_ms": 0,
            "file_path": str(wav_path),
        }

    if mode == "instant":
        if settings.app_env != "test":
            _resolve_model_source()
        if settings.app_env == "test" and os.environ.get("ALLOW_LIVE_TTS_IN_TESTS") != "1":
            raise TTSUnavailableError("OmniVoice live synthesis is skipped in test mode.")
        _spawn_background_synth(clean, norm_lang, clamped_speed, cache_key)
        return {
            "cache_key": cache_key,
            "audio_url": f"/api/tts/audio/{cache_key}.wav",
            "language": norm_lang,
            "provider": "omnivoice",
            "sample_rate": 24000,
            "duration_sec": 0.0,
            "cached": False,
            "pending": True,
            "latency_ms": 0,
        }

    model, prompt = _load_omnivoice_and_prompt()
    import soundfile as sf
    from omnivoice import OmniVoiceGenerationConfig

    with _SYNTH_LOCK:
        # Re-check cache after acquiring synthesis lock to deduplicate concurrent identical calls.
        if wav_path.is_file() and wav_path.stat().st_size > 44:
            info = sf.info(str(wav_path))
            return {
                "cache_key": cache_key,
                "audio_url": f"/api/tts/audio/{cache_key}.wav",
                "language": norm_lang,
                "provider": "omnivoice",
                "sample_rate": int(info.samplerate),
                "duration_sec": round(float(info.duration), 2),
                "cached": True,
                "latency_ms": 0,
                "file_path": str(wav_path),
            }

        t0 = time.perf_counter()
        cfg = OmniVoiceGenerationConfig(num_step=max(8, int(settings.omnivoice_num_step)))
        wavs = model.generate(
            text=clean,
            language=norm_lang,
            voice_clone_prompt=prompt,
            speed=clamped_speed,
            generation_config=cfg,
        )
        pcm = wavs[0].squeeze()
        tmp_path = out_dir / f".{cache_key}.{os.getpid()}.tmp.wav"
        sf.write(str(tmp_path), pcm, model.sampling_rate, subtype="PCM_16")
        tmp_path.replace(wav_path)
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        duration_sec = round(float(len(pcm)) / float(model.sampling_rate or 24000), 2)

        return {
            "cache_key": cache_key,
            "audio_url": f"/api/tts/audio/{cache_key}.wav",
            "language": norm_lang,
            "provider": "omnivoice",
            "sample_rate": int(model.sampling_rate),
            "duration_sec": duration_sec,
            "cached": False,
            "latency_ms": elapsed_ms,
            "file_path": str(wav_path),
        }


def resolve_tts_audio_path(cache_key: str) -> Path:
    """Safely resolve a synthesized WAV path from a validated cache identifier."""
    clean = (cache_key or "").strip().lower()
    if not _CACHE_FILENAME_RE.match(clean):
        raise TTSValidationError("Invalid audio cache key.")
    stem = clean[:-4] if clean.endswith(".wav") else clean
    path = (Path(get_settings().tts_cache_dir) / f"{stem}.wav").resolve()
    root = Path(get_settings().tts_cache_dir).resolve()
    if path.parent != root or not path.is_file():
        raise FileNotFoundError(f"Synthesized audio '{stem}' not found.")
    return path


def tts_health() -> dict[str, Any]:
    """Lightweight non-blocking OmniVoice readiness check for /health and /api/tts/status."""
    settings = get_settings()
    model_dir = Path(settings.omnivoice_model_path)
    model_ready = _is_local_model_ready(model_dir)
    ref_present = Path(settings.omnivoice_ref_audio_path).is_file()
    cache_dir = Path(settings.tts_cache_dir)
    cached_clips = len(list(cache_dir.glob("*.wav"))) if cache_dir.is_dir() else 0
    return {
        "enabled": bool(settings.omnivoice_enabled),
        "ready": bool(settings.omnivoice_enabled and model_ready and ref_present and settings.omnivoice_ref_text.strip()),
        "provider": "omnivoice",
        "model": "k2-fsa/OmniVoice",
        "model_downloaded": model_ready,
        "loaded_in_memory": _CACHED_MODEL is not None,
        "reference_audio_present": ref_present,
        "prompt_cached": Path(settings.omnivoice_prompt_cache_path).is_file(),
        "device": settings.omnivoice_device,
        "num_step": settings.omnivoice_num_step,
        "cached_clips": cached_clips,
    }


def schedule_tts_prewarm() -> None:
    """Load OmniVoice weights and warm core greeting prompts in the background at server startup."""
    settings = get_settings()
    if settings.app_env == "test" or not settings.omnivoice_enabled:
        return
    if not _is_local_model_ready(Path(settings.omnivoice_model_path)):
        return

    def _prewarm_worker() -> None:
        try:
            _load_omnivoice_and_prompt()
            core_greetings = [
                ("en", "Namaskar. Tell me your civic problem by voice or text in Marathi, Hindi, or English."),
                ("en", "Hello! How can I assist you with civic services today?"),
                ("hi", "नमस्कार! अपनी नागरिक समस्या या प्रश्न बोलकर या लिखकर बताएं।"),
                ("mr", "नमस्कार! तुमची नागरी समस्या किंवा प्रश्न मराठी, हिंदी किंवा इंग्रजीत सांगा."),
            ]
            for lang, phrase in core_greetings:
                synthesize_speech(phrase, language=lang, mode="blocking")
        except Exception as exc:
            logger.debug("OmniVoice startup prewarm skipped/failed: %s", exc)

    threading.Thread(target=_prewarm_worker, daemon=True, name="omnivoice-prewarm").start()
