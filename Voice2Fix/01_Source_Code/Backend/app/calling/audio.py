"""Per-call 16 kHz mono processing for Exotel. Filter state stays in memory for one call."""

from __future__ import annotations

from collections import deque

import numpy as np

from app.voice.stt.preprocess import SAMPLE_RATE, SileroVADSession, StreamNoiseFilter, resample_to_16k

FRAME_SAMPLES = 512
_HOP = FRAME_SAMPLES // 2
# Complementary squared windows give unity gain with a 16 ms overlap.
_WINDOW = np.sin(np.pi * (np.arange(FRAME_SAMPLES) + 0.5) / FRAME_SAMPLES).astype(np.float32)
_REFERENCE_SAMPLES = SAMPLE_RATE  # one second including Exotel's playback buffer


class PlaybackReference:
    """Subtract a delayed, scaled copy of the bot only when waveforms match closely."""

    def __init__(self) -> None:
        self._samples = np.empty(0, dtype=np.float32)
        self._last_chunk = float("-inf")

    def remember(self, pcm: bytes, sample_rate: int, now: float) -> None:
        if not pcm or len(pcm) % 2:
            return
        samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
        if sample_rate != SAMPLE_RATE:
            samples, _ = resample_to_16k(samples, sample_rate)
        if now - self._last_chunk > 1.0:
            self._samples = np.empty(0, dtype=np.float32)
        self._last_chunk = now
        self._samples = np.concatenate((self._samples, samples))[-_REFERENCE_SAMPLES:]

    def remove(self, frame: np.ndarray, now: float) -> np.ndarray:
        ref = self._samples
        n = frame.size
        if ref.size < n or now - self._last_chunk > 1.0:
            return frame
        energy = float(frame @ frame)
        if energy < n * 1e-7:
            return frame
        # Normalise per lag. Matching only the largest dot product biases the
        # estimate toward loud playback even when it is unrelated to the caller.
        cross = np.correlate(ref, frame, "valid")
        prefix = np.empty(ref.size + 1, dtype=np.float64)
        prefix[0] = 0
        np.cumsum(ref * ref, dtype=np.float64, out=prefix[1:])
        power = prefix[n:] - prefix[:-n]
        similarity = cross**2 / (energy * np.maximum(power, n * 1e-6))
        lag = int(np.argmax(similarity))
        if similarity[lag] < 0.70**2 or power[lag] < n * 1e-6:
            return frame
        scale = float(cross[lag] / power[lag])
        if abs(scale) > 1.5:
            return frame
        # Keep uncorrelated near-end speech during double talk.
        return frame - scale * ref[lag:lag + n]


class CallAudioProcessor:
    """Maintain independent filter, noise spectrum and echo history for one call."""

    def __init__(self, vad: SileroVADSession) -> None:
        self.vad = vad
        self.playback = PlaybackReference()
        self._filter = StreamNoiseFilter()
        self._previous = np.zeros(_HOP, dtype=np.float32)
        self._overlap = np.zeros(_HOP, dtype=np.float32)
        self._noise = np.zeros(_HOP + 1, dtype=np.float32)
        self._gain = np.ones_like(self._noise)
        self._energy_history: deque[float] = deque(maxlen=8)
        self._quiet_frames = 0

    def _suppress(self, samples: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        out = np.empty_like(samples)
        profile = np.zeros_like(self._noise)
        for i in (0, _HOP):
            half = samples[i:i + _HOP]
            block = np.concatenate((self._previous, half)) * _WINDOW
            self._previous = half
            spectrum = np.fft.rfft(block)
            power = np.abs(spectrum) ** 2
            profile += power * 0.5
            if self._quiet_frames >= 4:
                # Wiener gain with a floor to retain weak consonants. Open
                # quickly on speech and close slowly to avoid pumping.
                gain = np.clip(1 - 1.3 * self._noise / (power + 1e-10), 0.24, 1.0)
                gain[1:-1] = 0.2 * gain[:-2] + 0.6 * gain[1:-1] + 0.2 * gain[2:]
                self._gain += np.where(gain > self._gain, 0.85, 0.35) * (gain - self._gain)
                block = np.fft.irfft(spectrum * self._gain)
            filtered = block * _WINDOW
            out[i:i + _HOP] = self._overlap + filtered[:_HOP]
            self._overlap = filtered[_HOP:]
        return np.clip(out, -1.0, 1.0), profile

    def process(self, frame: np.ndarray, now: float, *, playback_active: bool) -> tuple[bytes, float]:
        """Return cleaned PCM16 and speech probability for a single 32 ms input."""
        clean = self._filter.process_frame(self.playback.remove(frame, now))
        enhanced, profile = self._suppress(clean)
        prob = self.vad.score_frame(enhanced)
        if not self.vad.is_onnx:
            # The energy detector alone labels a loud fan as continuous speech.
            # A stationary level or a flat broadband spectrum provides a second check.
            rms = float(np.sqrt(np.mean(clean * clean)))
            self._energy_history.append(rms)
            stable = (
                len(self._energy_history) == self._energy_history.maxlen
                and min(self._energy_history) > 0.85 * max(self._energy_history)
            )
            band = profile[6:110] + 1e-10
            flatness = np.exp(np.mean(np.log(band))) / np.mean(band)
            if stable or flatness > 0.65:
                prob = 0.0

        # Learn only in pauses. Never incorporate the user's voice or a
        # reflected prompt into a shared profile or another caller's session.
        level = self._filter.update_noise_floor(clean, prob)
        if prob < 0.18 and not playback_active and level < 0.12:
            self._quiet_frames += 1
            alpha = max(0.08, 1 / self._quiet_frames)
            self._noise += alpha * (profile - self._noise)
        if not self._filter.is_above_noise_floor(level, barge_in=playback_active):
            # Silero can still identify quiet speech over a loud fan.
            if not self.vad.is_onnx or prob < 0.85 or level < 0.002:
                prob = 0.0
        pcm = np.rint(enhanced * 32767.0).astype("<i2").tobytes()
        return pcm, prob
