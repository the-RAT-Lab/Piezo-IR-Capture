# Third-party software and assets

See the root [LICENSE](LICENSE) for Piezo IR Capture's project license. The components below carry their own notices.

## Included source and Git submodules

| Component | Where used | License or notice |
| --- | --- | --- |
| TinyWav by Martin Roth | `sandbox/c_conv/tinywav.c`, `tinywav.h`, and the accompanying CMake configuration | ISC. See the [local license](sandbox/c_conv/LICENSE) and the notices in the source headers. [Upstream TinyWav](https://github.com/mhroth/tinywav) |
| AudioFile by Adam Stark | `sandbox/cpp_conv/include/AudioFile.h` | MIT. The [vendored header](sandbox/cpp_conv/include/AudioFile.h) contains the full notice. [Upstream AudioFile](https://github.com/adamstark/AudioFile) |
| FFTConvolver and AudioFFT by HiFi-LoFi | `sandbox/cpp_conv/FFTConvolver` submodule | MIT. See the [license at the pinned revision](https://github.com/HiFi-LoFi/FFTConvolver/blob/f2cdeb04c42141d2caec19ca4f137398b2a76b85/COPYING.txt). The default AudioFFT backend credits Takuya Ooura's radix-4 routines. [Ooura FFT package](https://www.kurims.kyoto-u.ac.jp/~ooura/fft.html) |
| room-impulse-responses by RoyJames and contributors | `sandbox/assets/room-impulse-responses` submodule | Dataset index and download scripts. The pinned revision has no repository-wide license file. Its README lists terms separately for each dataset. [Pinned upstream README](https://github.com/RoyJames/room-impulse-responses/blob/6e06a11674ae88490db9ea36a8d80cd4bf68f881/README.md) |

## Python packages installed separately

The requirements files list the direct packages below. Pip installs their transitive dependencies. For a packaged release, consult the notices in the actual wheels or source distributions used for that build. Packages such as NumPy, SciPy, and PyTorch can include components with their own notices.

| Package | Workflow | Upstream license |
| --- | --- | --- |
| NumPy | IR CLI, capture app, research, sandbox | BSD-3-Clause for NumPy itself, with additional bundled notices. [NumPy license](https://github.com/numpy/numpy/blob/v2.4.4/LICENSE.txt) |
| SciPy | IR CLI, capture app, research, sandbox | BSD-3-Clause for SciPy itself, with additional bundled notices. [SciPy license](https://github.com/scipy/scipy/blob/v1.17.1/LICENSE.txt) |
| Matplotlib | Capture app, research, sandbox | Matplotlib license, based on the Python Software Foundation license. [Matplotlib license](https://github.com/matplotlib/matplotlib/blob/v3.10.8/LICENSE/LICENSE) |
| sounddevice | Capture app | MIT. The pip distribution can also supply the PortAudio native library on macOS and Windows. [sounddevice installation notes](https://python-sounddevice.readthedocs.io/en/0.5.5/installation.html) · [PortAudio license](https://github.com/PortAudio/portaudio/blob/master/LICENSE.txt) |
| librosa | Research and optional MFCC/DTW validation in the capture app | ISC. [librosa license](https://github.com/librosa/librosa/blob/0.11.0/LICENSE.md) |
| dtw-python | Research | GPL-3.0-or-later. [dtw-python 1.7.4](https://pypi.org/project/dtw-python/1.7.4/) |
| noisereduce | Research | MIT. [noisereduce license](https://github.com/timsainb/noisereduce/blob/v3.0.3/LICENSE) |
| pandas | Research | BSD-3-Clause. [pandas license](https://github.com/pandas-dev/pandas/blob/v3.0.2/LICENSE) |
| tqdm | Research | MIT and MPL-2.0 terms as described by upstream. [tqdm license](https://github.com/tqdm/tqdm/blob/v4.67.3/LICENCE) |
| PyTorch (`torch`) | Optional sandbox | BSD-3-Clause for PyTorch itself, with additional bundled notices. [PyTorch license](https://github.com/pytorch/pytorch/blob/v2.8.0/LICENSE) |
| TorchAudio (`torchaudio`) | Optional sandbox | BSD-2-Clause. [TorchAudio license](https://github.com/pytorch/audio/blob/v2.8.0/LICENSE) |

PyInstaller is used to build the standalone capture application and is listed
in `packaging/requirements-build.txt`. Its
GPL-licensed bootloader includes an exception for distributing bundled
applications. [PyInstaller license and exception](https://pyinstaller.org/en/stable/license.html)

The macOS signing and notarization resources in `packaging/mac/` were
adapted from Puke Studio and contributors' packaging workflow (AGPLv3).
[Upstream packaging](https://github.com/the-RAT-Lab/Puke/tree/fe7727ab/packaging/mac) ·
[Upstream license](https://github.com/the-RAT-Lab/Puke/blob/fe7727ab/LICENSE)

## Audio assets

- The sandbox download script fetches the MIT Acoustical Reverberation Scene Statistics Survey by James Traer and Josh H. McDermott. The dataset page provides a download and citation details. The submodule's dataset index lists the license as unspecified. [MIT IR Survey](https://mcdermottlab.mit.edu/Reverb/IR_Survey.html)
- The optional piano-note input is supplied locally. The repository has no per-file source or license notice for the checked-in `sandbox/assets/note_with_reverb.*` renders or the legacy sandbox WAVs. Confirm their provenance and terms before redistributing them separately.


## Application artwork

The app icons are scaled from the supplied `assets/PiezoIRCapture.png`. The About dialog uses a PNG rendering of the supplied RATLab logo, `assets/rat.svg`. [The RATLab](https://theratlab.org)
