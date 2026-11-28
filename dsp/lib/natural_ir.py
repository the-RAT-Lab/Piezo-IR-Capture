"""Transfer estimation for synchronous recordings of guitar performances."""

from dataclasses import dataclass

import numpy as np
from scipy.fft import irfft, rfft, rfftfreq
from scipy.ndimage import gaussian_filter1d
from scipy.signal import get_window


STYLES = ("Fingerstyle", "Strumming")
IR_NAMES = (*STYLES, "Universal")
IR_LENGTHS = (1024, 2048, 4096, 8192, 16384)
METHODS = ("H1", "ACDW-style", "Wiener-style", "Inverse baseline")


@dataclass(frozen=True)
class Take:
    rate: int
    audio: np.ndarray
    sources: tuple[str, ...]

    def __post_init__(self):
        if self.rate <= 0 or self.audio.ndim != 2 or self.audio.shape[1] != 2 or not len(self.audio):
            raise ValueError("A take must contain synchronized pickup and mic audio.")
        if not np.all(np.isfinite(self.audio)):
            raise ValueError("The take contains invalid audio samples.")


@dataclass(frozen=True)
class Analysis:
    fft_size: int = 8192
    window: str = "hann"
    overlap: float = .75
    ir_length: int = 4096
    floor_db: float = -55
    max_gain_db: float = 18
    phase: str = "Measured"
    pooling: str = "Style balanced"
    fingerstyle_weight: float = .5
    delay_samples: int | None = None
    method: str = "H1"

    def __post_init__(self):
        if self.fft_size not in (2048, 4096, 8192, 16384, 32768) or self.ir_length not in IR_LENGTHS:
            raise ValueError("Choose an analysis FFT size and IR length from the available sizes.")
        if self.window not in ("hann", "hamming", "blackman") or not 0 <= self.overlap <= .95:
            raise ValueError("Choose a supported window and overlap between 0 and 95%.")
        if not -120 <= self.floor_db <= -10 or not 0 <= self.max_gain_db <= 60:
            raise ValueError("Regularization floor must be −120 to −10 dB, and maximum gain 0 to 60 dB.")
        if self.phase not in ("Measured", "Minimum") or self.pooling not in ("Style balanced", "Energy weighted"):
            raise ValueError("Invalid phase or Universal pooling mode.")
        if not 0 <= self.fingerstyle_weight <= 1 or self.method not in METHODS:
            raise ValueError("Choose an estimator and a fingerstyle weight between 0 and 100%.")

    @property
    def size(self):
        # Increase the actual window, not just the inverse FFT or exported WAV size.
        return max(self.fft_size, 2 * self.ir_length)


@dataclass(frozen=True)
class Spectra:
    pickup: np.ndarray
    mic: np.ndarray
    cross: np.ndarray
    frames: int


@dataclass(frozen=True)
class Transfer:
    ir: np.ndarray
    original: np.ndarray
    response: np.ndarray
    spectra: Spectra
    coherence: np.ndarray
    regularization: np.ndarray
    low_excitation: np.ndarray
    substantial_regularization: np.ndarray
    unreliable: np.ndarray
    snr_db: np.ndarray | None
    delay: int
    discarded_energy: float


@dataclass(frozen=True)
class Measurement:
    rate: int
    settings: Analysis
    frequency: np.ndarray
    transfers: dict[str, Transfer]
    style_delays: dict[str, int]


def observe(take, settings):
    """Accumulate one-sided Welch densities in bounded-memory batches."""
    size = settings.size
    hop = max(1, round(size * (1 - settings.overlap)))
    frames = np.lib.stride_tricks.sliding_window_view(take.audio, size, axis=0)[::hop] if len(take.audio) >= size else ()
    if len(frames) < 3:
        raise ValueError(f"{take.sources[0]} needs at least three analysis windows "
                         f"({(size + 2 * hop) / take.rate:.2f} seconds at these settings).")
    window = get_window(settings.window, size)
    scale = np.full(size // 2 + 1, 2 / (len(frames) * take.rate * np.sum(window ** 2)))
    scale[[0, -1]] *= .5
    power = np.zeros((2, scale.size))
    cross = np.zeros(scale.size, dtype=np.complex128)
    for start in range(0, len(frames), 32):
        block = frames[start:start + 32]
        spectrum = rfft((block - block.mean(axis=-1, keepdims=True, dtype=np.float64)) * window, axis=-1)
        power += np.sum(np.abs(spectrum) ** 2, axis=0)
        cross += np.sum(spectrum[:, 0].conj() * spectrum[:, 1], axis=0)
    return Spectra(power[0] * scale, power[1] * scale, cross * scale, len(frames))


def _divide(numerator, denominator):
    return np.divide(numerator, denominator, out=np.zeros_like(numerator), where=denominator > 0)


def _delay(spectra, settings, rate):
    limit = min(round(rate * .02), settings.size // 4)
    if settings.delay_samples is not None:
        if abs(settings.delay_samples) > limit:
            raise ValueError(f"Channel delay must be within ±{limit} samples for these settings.")
        return settings.delay_samples
    # Prefer bins with meaningful pickup energy and consistent cross-channel phase.
    loud = spectra.pickup > np.max(spectra.pickup) * 1e-4
    correlation = irfft(_divide(spectra.cross, np.sqrt(spectra.pickup * spectra.mic)) * loud)
    centered = np.roll(correlation, limit)[:2 * limit + 1]
    return int(np.argmax(np.abs(centered))) - limit


def _minimum_phase(magnitude, lifter=None):
    cepstrum = irfft(np.log(np.maximum(magnitude, 1e-12)))
    half = len(cepstrum) // 2
    cepstrum[1:half] *= 2
    cepstrum[half + 1:] = 0
    if lifter is not None:
        cepstrum[1:lifter] *= .5 + .5 * np.cos(np.pi * np.arange(1, lifter) / lifter)
        cepstrum[lifter:] = 0
    return np.exp(rfft(cepstrum))


def _pool(items, settings, angular, delays):
    weights = [settings.fingerstyle_weight, 1 - settings.fingerstyle_weight]
    if settings.pooling == "Style balanced":
        weights = [w / np.sum(s.pickup) for w, s in zip(weights, items)]
    else:
        weights = [w * s.frames for w, s in zip(weights, items)]
    weights = np.array(weights) / np.sum(weights)
    pooled = Spectra(
        sum(w * s.pickup for w, s in zip(weights, items)),
        sum(w * s.mic for w, s in zip(weights, items)),
        sum(w * s.cross * np.exp(1j * angular * d) for w, s, d in zip(weights, items, delays)),
        sum(s.frames for s in items),
    )
    return pooled, weights


def _estimate(s, noise, settings, rate, angular, delay):
    peak = s.pickup.max()
    floor = peak * 10 ** (settings.floor_db / 10)
    regularization = np.maximum(floor, .01 * gaussian_filter1d(s.pickup, 4))
    if noise is not None:
        regularization = np.maximum(regularization, noise.pickup)
    original = _divide(s.cross, s.pickup)
    cap = 10 ** (settings.max_gain_db / 20)
    if settings.method == "ACDW-style":
        magnitude = np.sqrt(_divide(s.mic, s.pickup + regularization))
        response = _minimum_phase(magnitude, max(2, round(.005 * rate)))
    elif settings.method == "Wiener-style":
        # With no noise take, use the regularization curve as a noise-power proxy.
        response = original * np.clip(1 - _divide(regularization, s.pickup), 0, 1)
    elif settings.method == "Inverse baseline":
        response = original
    else:
        response = s.cross / (s.pickup + regularization)
    gain_limited = np.abs(response) > cap
    response = response * np.minimum(1, cap / np.maximum(np.abs(response), 1e-12))

    weak = s.pickup <= floor
    substantial = regularization >= .25 * s.pickup
    coherence = np.clip(_divide(np.abs(s.cross) ** 2, s.pickup * s.mic), 0, 1)
    unreliable = weak | substantial | gain_limited | (coherence < .5)
    snr = None
    if noise is not None:
        power = np.stack((s.pickup, s.mic))
        noise_power = np.maximum(np.stack((noise.pickup, noise.mic)), 1e-24)
        snr = 10 * np.log10(np.maximum(power - noise_power, 1e-24) / noise_power)

    if settings.phase == "Minimum" or settings.method == "ACDW-style":
        kernel = irfft(_minimum_phase(np.abs(response)))
        ir = kernel[:settings.ir_length].copy()
    else:
        kernel = irfft(response * np.exp(1j * angular * delay))
        preroll = min(round(.002 * rate), settings.ir_length // 8)
        ir = np.concatenate((kernel[-preroll:], kernel[:settings.ir_length - preroll])) if preroll else kernel[:settings.ir_length].copy()
        if preroll > 1:
            ir[:preroll] *= .5 - .5 * np.cos(np.pi * np.arange(preroll) / preroll)
    tail = min(settings.ir_length // 8, round(.005 * rate))
    if tail > 1:
        ir[-tail:] *= .5 + .5 * np.cos(np.linspace(0, np.pi, tail))
    total = np.sum(kernel ** 2)
    if not np.all(np.isfinite(ir)) or np.max(np.abs(ir)) < 1e-10:
        raise ValueError("No usable transfer was recovered. Check input gain, excitation and estimation settings.")
    loss = float(np.clip(1 - np.sum(ir ** 2) / total, 0, 1))
    return Transfer(ir.astype(np.float32), original, response, s, coherence, regularization, weak,
                    substantial, unreliable, snr, delay, loss)


def analyze(takes, settings, noise_take=None):
    finger, strum = (takes[name] for name in STYLES)
    rate = finger.rate
    if strum.rate != rate or (noise_take is not None and noise_take.rate != rate):
        raise ValueError("Fingerstyle, strumming and any noise take must share a sample rate.")
    for style in STYLES:
        if np.max(np.abs(takes[style].audio)) >= .999:
            raise ValueError(f"{style} reaches full scale. Check for clipping before estimating an IR.")
    if noise_take is not None and np.max(np.abs(noise_take.audio)) >= .999:
        raise ValueError("The noise take reaches full scale. Record it again with the capture gains.")
    items = [observe(takes[style], settings) for style in STYLES]
    if any(min(s.pickup.max(), s.mic.max()) < 1e-18 for s in items):
        raise ValueError("Both pickup and microphone must contain a measurable performance in each take.")
    frequency = rfftfreq(settings.size, 1 / rate)
    angular = 2 * np.pi * frequency / rate
    delays = {name: _delay(s, settings, rate) for name, s in zip(STYLES, items)}
    noise = observe(noise_take, settings) if noise_take is not None else None
    pooled, _ = _pool(items, settings, angular, delays.values())
    transfers = {name: _estimate(s, noise, settings, rate, angular, delays[name]) for name, s in zip(STYLES, items)}
    # Pooling weights sum to one so the noise take stays in the same PSD units.
    transfers["Universal"] = _estimate(pooled, noise, settings, rate, angular, 0)
    return Measurement(rate, settings, frequency, transfers, delays)
