"""Audio preprocessing and shared-session Silero ONNX VAD for high-accuracy STT.

Uses Pipecat's bundled silero_vad.onnx with isolated per-session recurrent states so
concurrent WebSocket/REST requests share one ONNX session without corrupting state.
Falls back cleanly to energy-based trimming if ONNX runtime or model file is absent.
"""

from __future__ import annotations

import logging
import math
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from scipy.signal import butter, iirnotch, istft, resample_poly, sosfilt, sosfiltfilt, stft, tf2sos

logger = logging.getLogger("voice2fix.voice.stt.preprocess")

SAMPLE_RATE = 16000
_SILERO_WINDOW = 512  # 32 ms at 16 kHz
_SILERO_CONTEXT = 64
_SILERO_RESET_SAMPLES = SAMPLE_RATE * 2
_SILERO_LOW_WINDOWS = 5

# 95-7600 Hz bandpass strips sub-100 Hz traffic/wind rumble while preserving full speech clarity.
_BANDPASS_SOS = butter(4, [95.0, 7600.0], btype="bandpass", fs=SAMPLE_RATE, output="sos")
# Narrow 50 Hz + 100 Hz notches strip Indian AC mains hum and its 2nd harmonic without hurting voice.
_NOTCH_50_SOS = tf2sos(*iirnotch(50.0, Q=25.0, fs=SAMPLE_RATE))
_NOTCH_100_SOS = tf2sos(*iirnotch(100.0, Q=25.0, fs=SAMPLE_RATE))
_STREAM_FILTER_SOS = np.vstack(
    [
        butter(2, 95.0, btype="highpass", fs=SAMPLE_RATE, output="sos"),
        _NOTCH_50_SOS,
        _NOTCH_100_SOS,
    ]
)


class StreamNoiseFilter:
    """Causal, stateful per-call filter (95 Hz HPF + 50/100 Hz notch + adaptive noise-floor EMA).

    Runs in <0.1 ms per 32 ms frame with zero extra dependencies and no frame-boundary clicks.
    """

    def __init__(self, sample_rate: int = SAMPLE_RATE) -> None:
        if sample_rate != SAMPLE_RATE:
            raise ValueError(f"StreamNoiseFilter expects {SAMPLE_RATE} Hz mono audio.")
        self._sos = _STREAM_FILTER_SOS
        self._zi = np.zeros((self._sos.shape[0], 2), dtype=np.float64)
        self._noise_rms: float | None = None

    @property
    def noise_rms(self) -> float:
        return 0.003 if self._noise_rms is None else self._noise_rms

    def reset(self) -> None:
        self._zi = np.zeros((self._sos.shape[0], 2), dtype=np.float64)
        self._noise_rms = None

    def process_frame(self, frame: np.ndarray) -> np.ndarray:
        """Apply continuous DC/rumble/mains-hum cancellation across streaming PCM frames."""
        x = np.asarray(frame, dtype=np.float32).reshape(-1)
        if x.size == 0 or not bool(np.isfinite(x).all()):
            return x
        y, self._zi = sosfilt(self._sos, x.astype(np.float64, copy=False), zi=self._zi)
        return np.clip(y, -1.0, 1.0).astype(np.float32, copy=False)

    def update_noise_floor(self, frame: np.ndarray, speech_prob: float) -> float:
        """Track ambient noise RMS using non-speech frames (fast drop, slow rise)."""
        rms = float(np.sqrt(np.mean(frame * frame))) if frame.size else 0.0
        if speech_prob < 0.28 and rms < 0.12:
            if self._noise_rms is None:
                self._noise_rms = max(0.001, rms)
            elif rms < self._noise_rms:
                self._noise_rms = 0.75 * self._noise_rms + 0.25 * rms
            else:
                self._noise_rms = 0.96 * self._noise_rms + 0.04 * rms
        return rms

    def is_above_noise_floor(self, rms: float, *, barge_in: bool = False) -> bool:
        """Reject constant fan/traffic hiss whose RMS sits close to the ambient noise floor."""
        if self._noise_rms is None:
            return True
        mult = 1.65 if barge_in else 1.25
        min_floor = 0.008 if barge_in else 0.0035
        return rms >= max(min_floor, self._noise_rms * mult)

_ort_lock = threading.Lock()
_ort_session: Any | None = None
_ort_checked = False


def _get_silero_onnx_session() -> Any | None:
    """Lazily load one shared CPU ONNX InferenceSession for bundled silero_vad.onnx."""
    global _ort_session, _ort_checked
    if _ort_checked:
        return _ort_session
    with _ort_lock:
        if _ort_checked:
            return _ort_session
        _ort_checked = True
        try:
            import onnxruntime
            import pipecat.audio.vad.silero as ps

            model_path = Path(ps.__file__).resolve().parent / "data" / "silero_vad.onnx"
            if not model_path.is_file():
                logger.warning("Bundled silero_vad.onnx not found; using energy VAD fallback.")
                return None
            opts = onnxruntime.SessionOptions()
            opts.inter_op_num_threads = 1
            opts.intra_op_num_threads = 1
            providers = (
                ["CPUExecutionProvider"]
                if "CPUExecutionProvider" in onnxruntime.get_available_providers()
                else None
            )
            _ort_session = onnxruntime.InferenceSession(
                str(model_path),
                providers=providers,
                sess_options=opts,
            )
            logger.info("Loaded shared Silero ONNX VAD session (%s).", model_path.name)
        except Exception as exc:
            logger.warning("Silero ONNX VAD unavailable (%s); using energy fallback.", type(exc).__name__)
            _ort_session = None
        return _ort_session


def silero_vad_available() -> bool:
    """Return True if the bundled Silero ONNX VAD model can be loaded."""
    return _get_silero_onnx_session() is not None


class SileroVADSession:
    """Per-stream stateful wrapper around the shared stateless Silero ONNX session."""

    def __init__(self, sample_rate: int = SAMPLE_RATE) -> None:
        if sample_rate != SAMPLE_RATE:
            raise ValueError(f"SileroVADSession expects {SAMPLE_RATE} Hz mono audio.")
        self._session = _get_silero_onnx_session()
        self._sr_arr = np.array(SAMPLE_RATE, dtype="int64")
        self.reset()

    @property
    def is_onnx(self) -> bool:
        return self._session is not None

    def reset(self) -> None:
        self._state = np.zeros((2, 1, 128), dtype="float32")
        self._context = np.zeros((1, _SILERO_CONTEXT), dtype="float32")
        self._samples_since_reset = 0
        self._low_conf_streak = 0

    def score_frame(self, frame_512: np.ndarray) -> float:
        """Score a single 512-sample (32 ms) float32 16 kHz mono frame -> speech probability [0, 1]."""
        x = np.asarray(frame_512, dtype=np.float32).reshape(-1)
        if x.size != _SILERO_WINDOW:
            padded = np.zeros(_SILERO_WINDOW, dtype=np.float32)
            n = min(x.size, _SILERO_WINDOW)
            padded[:n] = x[:n]
            x = padded

        if self._session is None:
            rms = float(np.sqrt(np.mean(x * x))) if x.size else 0.0
            return float(np.clip((rms - 0.008) / 0.04, 0.0, 1.0))

        chunk = x.reshape(1, _SILERO_WINDOW)
        model_in = np.concatenate((self._context, chunk), axis=1)
        out, new_state = self._session.run(
            None,
            {"input": model_in, "state": self._state, "sr": self._sr_arr},
        )
        self._state = np.asarray(new_state, dtype=np.float32)
        self._context = chunk[:, -_SILERO_CONTEXT:]
        prob = float(np.asarray(out).squeeze())

        # Periodic quiet-only state reset mirrors Pipecat's noise-drift fix.
        self._samples_since_reset += _SILERO_WINDOW
        if prob < 0.1:
            self._low_conf_streak += 1
        else:
            self._low_conf_streak = 0
        if (
            self._samples_since_reset >= _SILERO_RESET_SAMPLES
            and self._low_conf_streak >= _SILERO_LOW_WINDOWS
        ):
            self.reset()
        return max(0.0, min(1.0, prob))

    def score_audio(self, samples: np.ndarray) -> list[float]:
        """Score an entire 16 kHz mono utterance from a fresh recurrent state."""
        self.reset()
        x = np.asarray(samples, dtype=np.float32).reshape(-1)
        if x.size == 0:
            return []
        probs: list[float] = []
        for start in range(0, x.size, _SILERO_WINDOW):
            end = start + _SILERO_WINDOW
            frame = x[start:end]
            if frame.size < _SILERO_WINDOW // 4:
                break
            probs.append(self.score_frame(frame))
        return probs


@dataclass(frozen=True)
class SpeechMetrics:
    """Honest audio quality and VAD measurements computed on the actual input audio."""

    duration_s: float
    trimmed_duration_s: float
    speech_ratio: float
    snr_db: float | None
    vad_has_speech: bool
    vad_engine: str
    denoised: bool
    resampled_with: str


def resample_to_16k(samples: np.ndarray, orig_sr: int) -> tuple[np.ndarray, str]:
    """Resample mono float32 audio to 16 kHz using libsoxr HQ when installed, else scipy."""
    x = np.asarray(samples, dtype=np.float32).reshape(-1)
    if orig_sr == SAMPLE_RATE or x.size == 0:
        return x, "native"
    try:
        import soxr

        return np.asarray(soxr.resample(x, orig_sr, SAMPLE_RATE, quality="HQ"), dtype=np.float32), "soxr"
    except Exception:
        gcd = math.gcd(int(orig_sr), SAMPLE_RATE)
        return resample_poly(x, SAMPLE_RATE // gcd, int(orig_sr) // gcd).astype(np.float32, copy=False), "scipy"


def _spectral_denoise_stft(
    samples: np.ndarray,
    speech_mask_frames: np.ndarray,
    *,
    snr_db: float | None = None,
    gain_floor: float | None = None,
    noise_mult: float | None = None,
) -> np.ndarray:
    """Adaptive STFT Wiener-like spectral gating with 2D time+frequency smoothing.

    Zero extra dependencies; removes stationary fan, traffic, bike, and line hiss while
    adapting aggressiveness to measured SNR and preserving Marathi/Hindi consonants.
    """
    if samples.size < 1024:
        return samples
    # Adapt suppression strength to measured SNR without over-attenuating clean speech.
    if gain_floor is None or noise_mult is None:
        if snr_db is not None and snr_db < 6.0:
            eff_floor, eff_mult = 0.14, 1.85
        elif snr_db is not None and snr_db < 14.0:
            eff_floor, eff_mult = 0.18, 1.55
        elif snr_db is not None and snr_db < 22.0:
            eff_floor, eff_mult = 0.28, 1.25
        else:
            eff_floor, eff_mult = 0.22, 1.45
        gain_floor = eff_floor if gain_floor is None else gain_floor
        noise_mult = eff_mult if noise_mult is None else noise_mult

    nperseg = 512
    noverlap = 256
    _freqs, _times, zxx = stft(samples, fs=SAMPLE_RATE, nperseg=nperseg, noverlap=noverlap, boundary="zeros")
    mag = np.abs(zxx)
    n_t = mag.shape[1]
    if n_t < 6:
        return samples

    # Map 32 ms VAD frames onto 16 ms STFT hop indices
    vad_idx = np.clip((np.arange(n_t) * (nperseg - noverlap)) // _SILERO_WINDOW, 0, speech_mask_frames.size - 1)
    noise_cols = ~speech_mask_frames[vad_idx]
    if int(np.sum(noise_cols)) < 4:
        # Fallback: lowest-energy 20% of STFT frames (handles immediate speech over fan/road noise)
        frame_energy = np.mean(mag, axis=0)
        cutoff = float(np.percentile(frame_energy, 20))
        noise_cols = frame_energy <= cutoff
    if int(np.sum(noise_cols)) < 2:
        return samples

    noise_profile = np.median(mag[:, noise_cols], axis=1, keepdims=True)
    # Soft Wiener-like spectral gain
    ratio = mag / (noise_profile * noise_mult + 1e-7)
    gain = np.clip((ratio - 0.62) / 1.12, gain_floor, 1.0)

    # 2D smoothing (3-tap temporal + 3-bin frequency) suppresses musical-noise artifacts
    if n_t >= 3:
        smoothed = gain.copy()
        smoothed[:, 1:-1] = 0.25 * gain[:, :-2] + 0.5 * gain[:, 1:-1] + 0.25 * gain[:, 2:]
        gain = smoothed
    if gain.shape[0] >= 3:
        f_smooth = gain.copy()
        f_smooth[1:-1, :] = 0.2 * gain[:-2, :] + 0.6 * gain[1:-1, :] + 0.2 * gain[2:, :]
        gain = f_smooth

    _, enhanced = istft(zxx * gain, fs=SAMPLE_RATE, nperseg=nperseg, noverlap=noverlap, input_onesided=True)
    out = np.asarray(enhanced[: samples.size], dtype=np.float32)
    if out.size < samples.size:
        out = np.pad(out, (0, samples.size - out.size))
    return out


def enhance_audio_for_stt(
    samples_16k: np.ndarray,
    *,
    trim_silence: bool = True,
    denoise: bool = True,
    target_dbfs: float = -20.0,
    pad_ms: int = 320,
    vad_session: SileroVADSession | None = None,
    resampled_with: str = "native",
) -> tuple[np.ndarray, SpeechMetrics]:
    """Run DC removal, 80-7600 Hz bandpass, Silero VAD trimming, conditional denoise, and AGC."""
    raw = np.asarray(samples_16k, dtype=np.float32).reshape(-1)
    if raw.size == 0 or not bool(np.isfinite(raw).all()):
        return raw, SpeechMetrics(
            duration_s=0.0,
            trimmed_duration_s=0.0,
            speech_ratio=0.0,
            snr_db=None,
            vad_has_speech=False,
            vad_engine="none",
            denoised=False,
            resampled_with=resampled_with,
        )

    duration_s = float(raw.size) / float(SAMPLE_RATE)
    x = raw - float(np.mean(raw))

    # 4th-order Butterworth zero-phase bandpass + 50/100 Hz mains-hum notches.
    if x.size > 64:
        try:
            x = sosfiltfilt(_BANDPASS_SOS, x).astype(np.float32, copy=False)
            x = sosfiltfilt(_NOTCH_50_SOS, x).astype(np.float32, copy=False)
            x = sosfiltfilt(_NOTCH_100_SOS, x).astype(np.float32, copy=False)
        except Exception:
            pass

    vad = vad_session if vad_session is not None else SileroVADSession()
    vad_engine = "silero_onnx" if vad.is_onnx else "energy_fallback"
    probs = vad.score_audio(x)

    if probs:
        prob_arr = np.asarray(probs, dtype=np.float32)
        # Hysteresis protects soft initial Marathi/Hindi consonants while rejecting hum.
        speech_mask = prob_arr >= 0.35
        if not bool(np.any(speech_mask)) and float(np.max(prob_arr)) >= 0.28:
            speech_mask = prob_arr >= 0.28
        # Expand detected speech by 1 frame on each side for SNR & denoising safety.
        if bool(np.any(speech_mask)):
            expanded = speech_mask.copy()
            expanded[1:] |= speech_mask[:-1]
            expanded[:-1] |= speech_mask[1:]
        else:
            expanded = speech_mask

        speech_ratio = float(np.mean(speech_mask))
        # Estimate SNR only from genuine speech vs non-speech segments.
        snr_db: float | None = None
        speech_idxs = np.where(speech_mask)[0]
        noise_idxs = np.where(~expanded)[0]
        if speech_idxs.size >= 2 and noise_idxs.size >= 3:
            sp_rms_vals = []
            for idx in speech_idxs:
                seg = x[idx * _SILERO_WINDOW : (idx + 1) * _SILERO_WINDOW]
                if seg.size:
                    sp_rms_vals.append(float(np.sqrt(np.mean(seg * seg))))
            ns_rms_vals = []
            for idx in noise_idxs:
                seg = x[idx * _SILERO_WINDOW : (idx + 1) * _SILERO_WINDOW]
                if seg.size:
                    ns_rms_vals.append(float(np.sqrt(np.mean(seg * seg))))
            if sp_rms_vals and ns_rms_vals:
                sp_rms = float(np.median(sp_rms_vals))
                ns_rms = max(float(np.median(ns_rms_vals)), 1e-6)
                if sp_rms > 1e-6:
                    snr_db = round(20.0 * math.log10(sp_rms / ns_rms), 1)

        overall_rms = float(np.sqrt(np.mean(x * x)))
        max_prob = float(np.max(prob_arr))
        vad_has_speech = bool(np.any(speech_mask)) and (max_prob >= 0.35 or overall_rms >= 0.012)
        if not vad_has_speech and overall_rms >= 0.025 and max_prob >= 0.20:
            # Guard against extreme background loudness suppressing Silero score on valid speech.
            vad_has_speech = True
    else:
        speech_mask = np.zeros(0, dtype=bool)
        speech_ratio = 0.0
        snr_db = None
        vad_has_speech = float(np.sqrt(np.mean(x * x))) >= 0.01

    denoised = False
    if denoise and vad_has_speech and speech_mask.size >= 6:
        should_denoise = (snr_db is not None and snr_db < 22.0) or (
            snr_db is None and float(np.percentile(np.abs(x), 10)) > 0.006
        )
        if should_denoise:
            try:
                x = _spectral_denoise_stft(x, speech_mask, snr_db=snr_db)
                denoised = True
            except Exception as exc:
                logger.debug("Spectral denoise skipped: %s", type(exc).__name__)

    if trim_silence and vad_has_speech and speech_mask.size > 0 and bool(np.any(speech_mask)):
        active = np.where(speech_mask)[0]
        pad_samples = int(max(100, pad_ms) * SAMPLE_RATE / 1000)
        start_sample = max(0, int(active[0]) * _SILERO_WINDOW - pad_samples)
        end_sample = min(x.size, int(active[-1] + 1) * _SILERO_WINDOW + pad_samples)
        if end_sample - start_sample >= int(0.25 * SAMPLE_RATE):
            x = x[start_sample:end_sample]

    # Soft RMS loudness normalization toward -20 dBFS (prevents quiet phone speech loss).
    rms = float(np.sqrt(np.mean(x * x))) if x.size else 0.0
    if vad_has_speech and rms >= 0.0015:
        target_rms = 10.0 ** (target_dbfs / 20.0)
        gain = max(0.5, min(8.0, target_rms / rms))
        peak = float(np.max(np.abs(x)))
        if peak * gain > 0.94:
            gain = 0.94 / max(peak, 1e-6)
        x = np.clip(x * gain, -0.98, 0.98).astype(np.float32, copy=False)

    trimmed_duration_s = float(x.size) / float(SAMPLE_RATE)
    return x, SpeechMetrics(
        duration_s=round(duration_s, 4),
        trimmed_duration_s=round(trimmed_duration_s, 4),
        speech_ratio=round(speech_ratio, 3),
        snr_db=snr_db,
        vad_has_speech=vad_has_speech,
        vad_engine=vad_engine,
        denoised=denoised,
        resampled_with=resampled_with,
    )
