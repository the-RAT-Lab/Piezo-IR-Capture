"""Read WAV samples with a common full-scale convention."""

import numpy as np
from scipy.io import wavfile


def load_wav(path, dtype=np.float64):
    rate, samples = wavfile.read(path)
    if samples.dtype.kind in "iu":
        scale = 2 ** (np.iinfo(samples.dtype).bits - 1)
        unsigned = samples.dtype.kind == "u"
        samples = samples.astype(dtype) / scale
        if unsigned:
            samples -= 1.0
    return rate, samples.astype(dtype, copy=False)
