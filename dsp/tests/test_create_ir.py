import contextlib
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from scipy.io import wavfile
from scipy.signal import lfilter

from dsp.create_ir import main
from dsp.lib.transfer_ir import estimate_ir


class CreateIRTests(unittest.TestCase):
    rate = 48000

    def setUp(self):
        self.piezo = np.random.default_rng(0).normal(0.0, 0.1, self.rate)
        self.mic = lfilter([1.0, 0.35], [1.0], self.piezo)

    def test_recovers_known_filter_in_the_correct_direction(self):
        ir = estimate_ir(self.piezo, self.mic, self.rate)
        self.assertEqual(ir.shape, (7680,))
        self.assertEqual(ir.dtype, np.float32)
        np.testing.assert_allclose(ir[:3], [1.0, 0.35, 0.0], atol=0.015)

    def test_cli_exports_same_ir_for_mono_pair_and_stereo_take(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            piezo = (self.piezo * 32768).astype(np.int16)
            mic = (self.mic * 32768).astype(np.int16)
            wavfile.write(root / "piezo.wav", self.rate, piezo)
            wavfile.write(root / "mic.wav", self.rate, mic)
            wavfile.write(root / "take.wav", self.rate, np.column_stack((piezo, mic)))

            separate = ["--piezo", str(root / "piezo.wav"), "--mic", str(root / "mic.wav")]
            with contextlib.redirect_stdout(io.StringIO()):
                main([*separate, "-o", str(root / "pair-ir.wav")])
                main(["--stereo", str(root / "take.wav"), "-o", str(root / "stereo-ir.wav")])

            rate, pair_ir = wavfile.read(root / "pair-ir.wav")
            self.assertEqual(rate, self.rate)
            self.assertEqual(pair_ir.dtype, np.float32)
            np.testing.assert_array_equal(pair_ir, wavfile.read(root / "stereo-ir.wav")[1])

            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main([*separate, "-o", str(root / "pair-ir.wav")])
            np.testing.assert_array_equal(pair_ir, wavfile.read(root / "pair-ir.wav")[1])

    def test_rejects_bad_inputs(self):
        with self.assertRaisesRegex(ValueError, "equal length"):
            estimate_ir(self.piezo[1:], self.mic, self.rate)
        with self.assertRaisesRegex(ValueError, "mic recording is silent"):
            estimate_ir(self.piezo, np.zeros_like(self.mic), self.rate)


if __name__ == "__main__":
    unittest.main()
