from dataclasses import replace
from threading import Event
import unittest
from unittest.mock import patch

import numpy as np
from scipy.signal import lfilter
import sounddevice as sd

from dsp.lib.live_capture import CaptureSettings, SWEEPS, make_excitation, record_transfer


class LiveCaptureTests(unittest.TestCase):
    settings = CaptureSettings(2, 4, 3, 1, 2, 48000, "Log · Guitar range", 3, -30)

    def test_sweeps_are_distinct_and_leave_silence_at_both_ends(self):
        patterns = [make_excitation(replace(self.settings, sweep=name)) for name in SWEEPS]
        for sweep in patterns:
            self.assertEqual(sweep.size, 216000)
            self.assertFalse(sweep[:24000].any())
            self.assertFalse(sweep[-48000:].any())
            self.assertLessEqual(np.max(np.abs(sweep)), 10 ** (-30 / 20) + 1e-7)
        for left, right in zip(patterns, patterns[1:]):
            self.assertFalse(np.array_equal(left, right))

    def test_routes_exciter_and_recovers_transfer_from_selected_inputs(self):
        excitation = make_excitation(self.settings)
        mic = lfilter([1.0, 0.35], [1.0], excitation).astype(np.float32)
        inputs = np.column_stack((mic, np.zeros_like(excitation), excitation))
        result, output = self.run_capture(inputs)
        np.testing.assert_array_equal(output[:excitation.size, 1], excitation)
        self.assertFalse(output[:, 0].any())
        self.assertFalse(output[excitation.size:].any())
        np.testing.assert_array_equal(result.recording, inputs[:, [2, 0]])
        self.assertEqual(result.sample_rate, 48000)
        self.assertEqual(result.ir.shape, (7680,))
        # Use a broadband synthetic pair to check the estimator's exact filter direction.
        noise = np.random.default_rng(0).normal(0.0, 0.05, excitation.size).astype(np.float32)
        noise[:24000] = 0
        inputs[:, 2] = noise
        inputs[:, 0] = lfilter([1.0, 0.35], [1.0], noise)
        result, _ = self.run_capture(inputs)
        np.testing.assert_allclose(result.ir[:3], [1.0, 0.35, 0.0], atol=0.02)

    def test_rejects_failed_takes(self):
        excitation = make_excitation(self.settings)
        inputs = np.column_stack((excitation, excitation, excitation))
        with self.assertRaisesRegex(RuntimeError, "Audio dropped"):
            self.run_capture(inputs, status="input overflow")
        inputs[25000, 0] = 1.0
        with self.assertRaisesRegex(ValueError, "Microphone input reached full scale"):
            self.run_capture(inputs)
        inputs[:, 0] = 0
        with self.assertRaisesRegex(ValueError, "Microphone sweep is too quiet"):
            self.run_capture(inputs)

    def test_cancellation_aborts_playback(self):
        cancel = Event()
        with (patch.object(sd, "check_input_settings"), patch.object(sd, "check_output_settings"),
              patch.object(sd, "Stream") as stream):
            active = stream.return_value.__enter__.return_value
            stream.return_value.__enter__.side_effect = lambda: (cancel.set() or active)
            with self.assertRaisesRegex(InterruptedError, "Capture cancelled"):
                record_transfer(self.settings, cancel)
            active.abort.assert_called_once_with()

    def run_capture(self, inputs, status=None):
        block_size = 257  # Exercise a final partial buffer.
        output = np.full((len(inputs) + block_size, 2), np.nan, dtype=np.float32)

        def enter():
            callback = stream.call_args.kwargs["callback"]
            for start in range(0, len(inputs), block_size):
                end = start + block_size
                block = np.zeros((block_size, 3), dtype=np.float32)
                block[:len(inputs[start:end])] = inputs[start:end]
                try:
                    callback(block, output[start:end], block_size, None, status)
                except (sd.CallbackStop, sd.CallbackAbort):
                    stream.call_args.kwargs["finished_callback"]()
                    return
            self.fail("Capture callback did not stop after the last sample")

        with (patch.object(sd, "check_input_settings"), patch.object(sd, "check_output_settings"),
              patch.object(sd, "Stream") as stream):
            stream.return_value.__enter__.side_effect = enter
            result = record_transfer(self.settings, Event())
            self.assertEqual(stream.call_args.kwargs["device"], (2, 4))
            self.assertEqual(stream.call_args.kwargs["channels"], (3, 2))
        end = block_size * ((len(inputs) + block_size - 1) // block_size)
        return result, output[:end]
