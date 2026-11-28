"""Recording, validation and export for natural-playing sessions."""

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from queue import SimpleQueue
import re
from tempfile import mkdtemp

import numpy as np
from scipy.io import wavfile
from scipy.signal import correlate, correlation_lags, oaconvolve, welch

from .audio_wav import load_wav
from .natural_ir import Take


def import_take(paths):
    paths = tuple(Path(path).resolve() for path in paths)
    rate, audio = load_wav(paths[0], dtype=np.float32)
    if len(paths) == 2:
        mic_rate, mic = load_wav(paths[1], dtype=np.float32)
        if mic_rate != rate or audio.ndim != 1 or mic.ndim != 1 or audio.shape != mic.shape:
            raise ValueError("Separate files must be mono WAVs with identical sample rates and lengths.")
        audio = np.column_stack((audio, mic))
    return Take(rate, audio, tuple(str(path) for path in paths))


def record_playing(device, pickup, mic, rate, stop, cancel):
    import sounddevice as sd

    if min(pickup, mic) < 1 or pickup == mic:
        raise ValueError("Choose two different inputs on the same interface.")
    if stop.is_set() or cancel.is_set():
        raise InterruptedError("Recording cancelled.")
    channels = [pickup - 1, mic - 1]
    blocks = SimpleQueue()
    dropped = []

    def receive(indata, _frames, _time, status):
        if status:
            dropped.append(str(status))
            raise sd.CallbackAbort
        blocks.put(indata[:, channels])

    with sd.InputStream(device=device, channels=max(pickup, mic), samplerate=rate,
                        dtype="float32", latency="high", callback=receive) as stream:
        while stream.active and not stop.wait(.05):
            if cancel.is_set():
                stream.abort()
                raise InterruptedError("Recording cancelled.")
        if not stop.is_set() and not dropped:
            raise RuntimeError("The interface stopped unexpectedly.")
    if cancel.is_set():
        raise InterruptedError("Recording cancelled.")
    if dropped:
        raise RuntimeError(f"Audio dropped during recording ({dropped[0]}).")
    captured = []
    while not blocks.empty():
        captured.append(blocks.get_nowait())
    if not captured:
        raise ValueError("No audio was recorded.")
    timestamp = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    source = f"Live capture {timestamp} (device {device}, pickup ch. {pickup}, mic ch. {mic})"
    return Take(rate, np.concatenate(captured), (source,))


@dataclass(frozen=True)
class Comparison:
    method: str
    ir: str
    style: str
    shift: int
    prediction_error_db: float
    spectral_error_db: float
    mfcc_distance: float | None


def check_holdouts(training, holdouts):
    if set(training).intersection(holdouts):
        raise ValueError("Training and validation roles must be distinct.")
    baseline = list(training.values())
    for style, take in holdouts.items():
        for other in baseline:
            if set(take.sources).intersection(other.sources) or (
                take.rate == other.rate and take.audio.shape == other.audio.shape
                and np.array_equal(take.audio, other.audio)
            ):
                raise ValueError(f"{style} reuses an existing take. Select an independent performance.")
        baseline.append(take)


def render(take, ir):
    return oaconvolve(take.audio[:, 0], ir)[:len(take.audio)]


def _align(candidate, mic, rate):
    # Estimate only a small timing correction, with no level or polarity fit.
    limit = min(round(.025 * rate), len(mic) // 8)
    size = min(len(mic), rate * 10)
    x, y = candidate[:size], mic[:size]
    lags = correlation_lags(size, size, mode="full")
    near = np.abs(lags) <= limit
    similarity = correlate(y - y.mean(), x - x.mean(), method="fft")
    delay = int(lags[near][np.argmax(np.abs(similarity[near]))])
    if delay > 0:
        return candidate[:-delay], mic[delay:], delay
    if delay < 0:
        return candidate[-delay:], mic[:delay], delay
    return candidate, mic, 0


def _metrics(candidate, mic, rate, mfcc):
    candidate, mic, shift = _align(candidate, mic, rate)
    error = float(np.sum((candidate - mic) ** 2, dtype=np.float64))
    energy = float(np.sum(mic ** 2, dtype=np.float64))
    prediction = 10 * np.log10(max(error, 1e-24) / max(energy, 1e-24))
    nperseg = min(4096, len(mic))
    _, reference = welch(mic, fs=rate, nperseg=nperseg)
    _, actual = welch(candidate, fs=rate, nperseg=nperseg)
    floor = max(float(reference.max()) * 1e-6, 1e-24)
    mask = reference > floor
    difference = 10 * np.log10(np.maximum(actual[mask], floor) / reference[mask])
    spectral = float(np.sqrt(np.mean(difference ** 2))) if mask.any() else float("inf")
    distance = _mfcc_dtw(candidate, mic, rate) if mfcc else None
    return shift, float(prediction), spectral, distance


def _mfcc_dtw(candidate, mic, rate):
    try:
        import librosa
    except ImportError as error:
        raise ValueError("MFCC/DTW requires librosa. Install it or clear the MFCC/DTW option.") from error
    # Use a bounded 8 s excerpt and compare timbre coefficients apart from overall level.
    # Choose the loudest block of the aligned reference to avoid scoring a silent lead-in.
    size = min(len(mic), rate * 8)
    starts = range(0, len(mic) - size + 1, max(1, size // 2))
    first = max(starts, key=lambda i: np.sum(mic[i:i + size] ** 2, dtype=np.float64))
    last = first + size
    hop = max(256, rate // 100)
    features = [librosa.feature.mfcc(y=s[first:last], sr=rate, hop_length=hop, n_mfcc=13)[2:13]
                for s in (candidate, mic)]
    costs, path = librosa.sequence.dtw(X=features[0], Y=features[1], global_constraints=True, band_rad=.1)
    return float(costs[-1, -1] / len(path))


def validate(measurements, training, holdouts, mfcc=False):
    check_holdouts(training, holdouts)
    rows = []
    for style, take in holdouts.items():
        mic = take.audio[:, 1]
        if len(mic) < take.rate // 4 or min(np.std(take.audio, axis=0, dtype=np.float64)) < 1e-7:
            raise ValueError(f"{style} needs a usable pickup and mic performance.")
        if np.max(np.abs(take.audio)) >= .999:
            raise ValueError(f"{style} reaches full scale. Check for clipping before validation.")
        rows.append(Comparison("Dry", "Pickup", style, *_metrics(take.audio[:, 0], mic, take.rate, mfcc)))
        for method, measurement in measurements.items():
            if take.rate != measurement.rate:
                raise ValueError(f"{style} must share the training sample rate.")
            for name, transfer in measurement.transfers.items():
                rows.append(Comparison(method, name, style, *_metrics(render(take, transfer.ir), mic, take.rate, mfcc)))
    return rows


def export_measurement(parent, measurement, metadata, takes, noise=None, comparisons=(), holdouts=None):
    prefix = "_".join(metadata.get(key, "").strip() for key in ("guitar", "microphone", "position"))
    prefix = re.sub(r"[^\w.-]+", "_", prefix).strip("._-")[:100] or "Guitar_IR"
    directory = Path(mkdtemp(prefix=f"{prefix}_", dir=parent))
    arrays = {"frequency_hz": measurement.frequency}
    summaries = {}
    for name, result in measurement.transfers.items():
        wavfile.write(directory / f"{prefix}_{name}.wav", measurement.rate, result.ir)
        summaries[name] = {"delay_removed_samples": result.delay, "discarded_energy_fraction": result.discarded_energy}
        for field in ("original", "response", "coherence", "regularization", "low_excitation",
                      "substantial_regularization", "unreliable", "snr_db"):
            values = getattr(result, field)
            if values is not None:
                arrays[f"{name}_{field}"] = values
        for field in ("pickup", "mic", "cross"):
            arrays[f"{name}_{field}_psd"] = getattr(result.spectra, field)
    np.savez_compressed(directory / "transfer-spectra.npz", **arrays)
    sources = {}
    for name, take in (takes | (holdouts or {}) | ({"Noise floor": noise} if noise else {})).items():
        filename = f"{name.replace(' ', '_')}_take.wav"
        wavfile.write(directory / filename, take.rate, take.audio.astype(np.float32, copy=False))
        sources[name] = {"original": take.sources, "archived_wav": filename, "channels": ["pickup", "microphone"]}
    minimum_phase = measurement.settings.method == "ACDW-style" or measurement.settings.phase == "Minimum"
    record = {
        "capture": metadata, "sample_rate": measurement.rate, "analysis": asdict(measurement.settings),
        "effective_fft_size": measurement.settings.size, "style_delays_removed_samples": measurement.style_delays,
        "effective_phase": "Minimum" if minimum_phase else "Measured",
        "transfers": summaries, "sources": sources, "comparison": [asdict(row) for row in comparisons],
    }
    (directory / "metadata.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    return directory
