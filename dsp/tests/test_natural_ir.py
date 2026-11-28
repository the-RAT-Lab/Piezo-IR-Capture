from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

import numpy as np
from scipy.io import wavfile
from scipy.signal import lfilter, welch
import sounddevice as sd

from dsp.lib.natural_ir import Analysis, IR_NAMES, METHODS, Take, analyze, observe
from dsp.lib.natural_session import export_measurement, import_take, record_playing, validate


class NaturalIRTests(unittest.TestCase):
    rate = 48000

    def take(self, name, seed, gain=.1, ir=(1., .25)):
        x = np.random.default_rng(seed).standard_normal(self.rate * 2) * gain
        y = lfilter(ir, [1.], x)
        return Take(self.rate, np.column_stack((x, y)).astype(np.float32), (name,))

    def test_welch_and_measured_phase_recover_filter_and_signed_delay(self):
        finger = self.take("finger", 0, ir=[0.] * 31 + [1., .25])
        strum = self.take("strum", 1, ir=[0.] * 47 + [1., .25])
        settings = Analysis()
        observed = observe(finger, settings)
        _, expected = welch(finger.audio[:, 0], fs=self.rate, window="hann", nperseg=8192, noverlap=6144)
        np.testing.assert_allclose(observed.pickup, expected, rtol=1e-5, atol=1e-12)
        result = analyze(dict(Fingerstyle=finger, Strumming=strum), settings)
        self.assertEqual(result.style_delays, {"Fingerstyle": 31, "Strumming": 47})
        for mode in IR_NAMES:
            transfer = result.transfers[mode]
            self.assertEqual(np.argmax(np.abs(transfer.ir)), 96)
            np.testing.assert_allclose(transfer.ir[96:99], [1., .25, 0.], atol=.025)
            self.assertGreater(np.median(transfer.coherence), .98)

    def test_pooling_preserves_gain_and_style_balance(self):
        takes = dict(Fingerstyle=self.take("finger", 2, .03, [.5]), Strumming=self.take("strum", 3, .12, [1.5]))
        settings = Analysis(phase="Minimum")
        balanced = analyze(takes, settings).transfers["Universal"]
        energy = analyze(takes, replace(settings, pooling="Energy weighted")).transfers["Universal"]
        finger_only = analyze(takes, replace(settings, fingerstyle_weight=1)).transfers["Universal"]
        self.assertAlmostEqual(float(balanced.ir[0]), 1., delta=.03)
        self.assertGreater(float(energy.ir[0]), 1.35)
        self.assertAlmostEqual(float(finger_only.ir[0]), .5, delta=.025)

    def test_long_ir_uses_longer_analysis_and_saved_artifacts_are_reusable(self):
        takes = dict(Fingerstyle=self.take("finger", 0), Strumming=self.take("strum", 1))
        noise = self.take("noise", 4, .001)
        settings = Analysis(ir_length=16384, phase="Minimum")
        result = analyze(takes, settings, noise)
        self.assertEqual(settings.size, 32768)
        with TemporaryDirectory() as parent:
            exported = export_measurement(parent, result, {"guitar": "Test Guitar"}, takes, noise)
            archive = json.loads((exported / "metadata.json").read_text())
            self.assertEqual(archive["effective_fft_size"], 32768)
            for name in IR_NAMES:
                rate, wav = wavfile.read(exported / f"Test_Guitar_{name}.wav")
                self.assertEqual((rate, len(wav)), (self.rate, 16384))
            with np.load(exported / "transfer-spectra.npz") as arrays:
                self.assertEqual(arrays["Universal_original"].size, 16385)
                self.assertEqual(arrays["Universal_snr_db"].shape, (2, 16385))
            saved = import_take((exported / "Fingerstyle_take.wav",))
            np.testing.assert_array_equal(saved.audio, takes["Fingerstyle"].audio)

    def test_heldout_matrix_and_duplicate_detection(self):
        takes = dict(Fingerstyle=self.take("finger", 0), Strumming=self.take("strum", 1))
        test = {"Test fingerstyle": self.take("held out finger", 2), "Test strumming": self.take("held out strum", 3)}
        settings = Analysis(phase="Minimum")
        results = {method: analyze(takes, replace(settings, method=method)) for method in METHODS}
        rows = validate(results, takes, test)
        self.assertEqual(len(rows), 2 * (len(METHODS) * 3 + 1))
        self.assertLess(rows[1].prediction_error_db, rows[0].prediction_error_db - 10)
        duplicate = replace(takes["Fingerstyle"], sources=("different name.wav",))
        with self.assertRaisesRegex(ValueError, "independent"):
            validate(results, takes, {"Test fingerstyle": duplicate})

    def test_live_recording_opens_input_only_and_maps_channels(self):
        stop = Event()
        cancel = Event()
        block = np.array([[.2, .3, .4], [.5, .6, .7]], dtype=np.float32)

        def enter():
            stream.call_args.kwargs["callback"](block, len(block), None, None)
            stop.set()
            return stream.return_value

        with patch.object(sd, "InputStream") as stream, patch.object(sd, "OutputStream") as output:
            stream.return_value.__enter__.side_effect = enter
            result = record_playing(4, 3, 1, self.rate, stop, cancel)
            output.assert_not_called()
            self.assertEqual(stream.call_args.kwargs["channels"], 3)
            np.testing.assert_array_equal(result.audio, block[:, [2, 0]])
