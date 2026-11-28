"""Estimate a minimum-phase piezo-to-microphone transfer filter."""

import numpy as np
from scipy.fft import irfft, next_fast_len, rfft


def estimate_ir(piezo, mic, sample_rate, *, ir_ms=160.0, cepstrum_ms=5.0):
    """Use a windowed log-magnitude ratio to produce a peak-normalized FIR."""
    if piezo.ndim != 1 or mic.ndim != 1 or piezo.shape != mic.shape:
        raise ValueError("piezo and mic must be aligned mono recordings of equal length")
    if sample_rate <= 0:
        raise ValueError("sample rate must be positive")

    ir_frames = _duration_frames(ir_ms, sample_rate, piezo.size, "IR length")
    cepstrum_frames = _duration_frames(cepstrum_ms, sample_rate, piezo.size, "cepstral window")
    fft_size = next_fast_len(max(piezo.size, 2 * max(ir_frames, cepstrum_frames)), real=True)

    log_ratio = _log_magnitude(mic, fft_size, "mic") - _log_magnitude(piezo, fft_size, "piezo")
    cepstrum = irfft(log_ratio, n=fft_size)

    # Fold the real cepstrum into its causal half to reconstruct minimum phase.
    # A raised-cosine lifter smooths the estimated response of the two pickups.
    causal = np.zeros(fft_size)
    causal[0] = cepstrum[0]
    lifter = 0.5 + 0.5 * np.cos(np.pi * np.arange(1, cepstrum_frames) / cepstrum_frames)
    causal[1:cepstrum_frames] = 2.0 * cepstrum[1:cepstrum_frames] * lifter
    ir = irfft(np.exp(rfft(causal)), n=fft_size)[:ir_frames]

    # Fade the truncation boundary without affecting the start of the filter.
    fade_frames = min(ir_frames // 10, round(0.005 * sample_rate))
    if fade_frames >= 2:
        ir[-fade_frames:] *= 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, fade_frames))

    peak = np.max(np.abs(ir))
    if not np.isfinite(peak) or peak <= 0:
        raise ValueError("could not estimate a usable IR from this recording pair")
    return (ir / peak).astype(np.float32)


def _duration_frames(ms, sample_rate, take_frames, label):
    if not np.isfinite(ms) or ms <= 0 or ms > 1000 * take_frames / sample_rate:
        raise ValueError(f"{label} must be positive and no longer than the recording")
    frames = round(ms * sample_rate / 1000)
    if frames < 1:
        raise ValueError(f"{label} must span at least one sample")
    return frames


def _log_magnitude(samples, fft_size, label):
    if not np.all(np.isfinite(samples)):
        raise ValueError(f"{label} recording contains non-finite samples")
    # A DC offset is not part of the guitar response.
    ac = samples - np.mean(samples, dtype=np.float64)
    if np.max(np.abs(ac)) < 1e-9:
        raise ValueError(f"{label} recording is silent or constant")
    magnitude = np.abs(rfft(ac, n=fft_size))
    # Keep spectral nulls and unexcited bins from dominating the ratio.
    floor = np.max(magnitude) * 1e-3
    return np.log(np.maximum(magnitude, floor))
