"""Play an excitation and record a synchronized piezo and microphone pair."""

from dataclasses import dataclass
from threading import Event
from time import monotonic

import numpy as np
import sounddevice as sd
from scipy.signal import chirp

from .transfer_ir import estimate_ir


SWEEPS = {
    "Log · Full range": ("logarithmic", 20, 20_000),
    "Log · Guitar range": ("logarithmic", 60, 12_000),
    "Linear · Full range": ("linear", 20, 20_000),
}
LEAD_SECONDS = 0.5
TAIL_SECONDS = 1.0


@dataclass(frozen=True)
class CaptureSettings:
    input_device: int
    output_device: int
    piezo_channel: int  # Interface channel numbers are one-based.
    mic_channel: int
    output_channel: int
    sample_rate: int
    sweep: str
    seconds: int
    level_db: float

    def __post_init__(self):
        if self.piezo_channel == self.mic_channel or min(self.piezo_channel, self.mic_channel) < 1:
            raise ValueError("Choose two different input channels for piezo and microphone.")
        if self.output_channel < 1:
            raise ValueError("Choose an interface output channel for the exciter.")
        if self.sample_rate not in (44100, 48000, 88200, 96000):
            raise ValueError("Choose a supported capture sample rate.")
        if self.sweep not in SWEEPS or self.seconds not in (3, 5, 10):
            raise ValueError("Choose a sweep and a duration of 3, 5, or 10 seconds.")
        if not -60 <= self.level_db <= -6:
            raise ValueError("Sweep level must be between −60 and −6 dBFS.")


@dataclass(frozen=True)
class CaptureResult:
    sample_rate: int
    recording: np.ndarray  # Left is piezo, right is microphone.
    ir: np.ndarray
    peak_db: tuple[float, float]


def make_excitation(settings):
    """Return a float32 mono sweep with fades and silence for room decay."""
    method, f0, f1 = SWEEPS[settings.sweep]
    rate = settings.sample_rate
    f1 = min(f1, 0.45 * rate)
    time = np.arange(rate * settings.seconds) / rate
    sweep = chirp(time, f0=f0, f1=f1, t1=settings.seconds, method=method)
    fade = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, round(0.01 * rate)))
    sweep[:fade.size] *= fade
    sweep[-fade.size:] *= fade[::-1]
    sweep *= 10 ** (settings.level_db / 20)
    return np.pad(sweep.astype(np.float32), (round(LEAD_SECONDS * rate), round(TAIL_SECONDS * rate)))


def record_transfer(settings, cancel):
    """Capture both signals in a single duplex stream and estimate their transfer IR."""
    if cancel.is_set():
        raise InterruptedError("Capture cancelled.")
    excitation = make_excitation(settings)
    recording = np.empty((excitation.size, 2), dtype=np.float32)
    position = 0
    stream_error = None
    finished = Event()
    piezo = settings.piezo_channel - 1
    mic = settings.mic_channel - 1
    output = settings.output_channel - 1

    def callback(indata, outdata, frames, _time, status):
        nonlocal position, stream_error
        outdata.fill(0)
        if status:
            stream_error = str(status)
            raise sd.CallbackAbort
        count = min(frames, excitation.size - position)
        end = position + count
        outdata[:count, output] = excitation[position:end]
        recording[position:end, 0] = indata[:count, piezo]
        recording[position:end, 1] = indata[:count, mic]
        position = end
        if position == excitation.size:
            raise sd.CallbackStop

    devices = (settings.input_device, settings.output_device)
    channels = (max(settings.piezo_channel, settings.mic_channel), settings.output_channel)
    rate = settings.sample_rate
    sd.check_input_settings(device=devices[0], channels=channels[0], samplerate=rate, dtype="float32")
    sd.check_output_settings(device=devices[1], channels=channels[1], samplerate=rate, dtype="float32")
    if cancel.is_set():
        raise InterruptedError("Capture cancelled.")

    with sd.Stream(samplerate=rate, device=devices, channels=channels, dtype="float32",
                   latency="high", callback=callback, finished_callback=finished.set) as stream:
        deadline = monotonic() + excitation.size / rate + 8
        while not finished.wait(0.05):
            if cancel.is_set():
                stream.abort()
                raise InterruptedError("Capture cancelled.")
            if monotonic() > deadline:
                stream.abort()
                raise RuntimeError("The interface stopped responding during capture.")

    if cancel.is_set():
        raise InterruptedError("Capture cancelled.")
    if stream_error:
        raise RuntimeError(f"Audio dropped during the take ({stream_error}). Try again.")
    if position != excitation.size:
        raise RuntimeError("The interface stopped before the take finished.")

    if not np.all(np.isfinite(recording)):
        raise ValueError("The interface returned invalid audio samples.")
    peaks = np.max(np.abs(recording), axis=0)
    lead_frames = round(LEAD_SECONDS * rate)
    reference = recording[lead_frames // 2:lead_frames]
    active = recording[lead_frames:lead_frames + rate * settings.seconds]
    for channel, label in enumerate(("Piezo", "Microphone")):
        if peaks[channel] >= 0.999:
            raise ValueError(f"{label} input reached full scale. Lower its interface gain and retry.")
        level = np.std(active[:, channel], dtype=np.float64)
        noise = np.std(reference[:, channel], dtype=np.float64)
        if level < max(10 ** (-65 / 20), 2 * noise):
            raise ValueError(f"{label} sweep is too quiet or too close to the room noise. Check the routing and gain.")

    ir = estimate_ir(recording[:, 0], recording[:, 1], rate)
    return CaptureResult(rate, recording, ir, tuple(20 * np.log10(peaks)))
