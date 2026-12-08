# Piezo IR Capture

Piezo IR Capture was created by [Violet Colwell](https://github.com/WheatleyTheCore) and [Nico](https://github.com/Nikoolaid) in the [the RATLab](https://theratlab.org), and adapted by [V.J. Manzo](https://vjmanzo.com); it was largely based on this [Piezo Preamp](https://github.com/ElectricGuitarInnovationLab/Piezo-IR-Preamp) research project. Piezo IR Capture is maintained, further developed, and expanded by [the RATLab](https://theratlab.org). 

This repository is the tool used to generate acoustic IRs the open-source [Puke Amp](https://github.com/ElectricGuitarInnovationLab/Puke-Amp) amp, cabinet, and pedal VST/AU plugin. Visit the [Puke Studio website](https://puke.studio) for more information, or send pull requests here to [contribute](CONTRIBUTING.md).

## Build a standalone application

Build on the target operating system with Python 3.13 and Tkinter. Use a
Python installer for the architecture you want to support. PyInstaller
bundles the Python runtime and capture dependencies. The optional MFCC/DTW
metric requires an additional dependency and is omitted from these builds.
[PyInstaller documentation](https://pyinstaller.org/en/stable/)

### Version and GitHub Actions builds

The application version lives in [dsp/version.py](dsp/version.py). Both
capture modes show it in **About Piezo IR Capture**. From a source checkout,
run `python -m dsp.capture_app --version` to print it.

Run **Build Piezo IR Capture** from the repository's **Actions** tab to
download versioned ZIP artifacts for Apple silicon Macs, Intel Macs, and
64-bit Windows. A manual run only uploads artifacts. To prepare a release,
update and commit the version, then push a matching tag such as `v0.2.0`.
After all three builds pass, the workflow creates a draft GitHub release
with the ZIPs and SHA-256 checksums.

GitHub Actions builds use ad-hoc signing on macOS and are unsigned on Windows.
For a Developer ID-signed and notarized Mac build, use the local steps below.

### macOS

From the repository root in Terminal, run:

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r packaging/requirements-build.txt
.venv/bin/python -m PyInstaller packaging/PiezoIRCapture.spec
```

Open `dist/Piezo IR Capture.app` in Finder for natural-playing capture.
Allow microphone access when prompted. To open the mechanical sweep workflow,
run this from the repository root:

```sh
open "dist/Piezo IR Capture.app" --args --sweep
```

Quit an open copy before switching workflows.

#### Sign and notarize on your Mac

After installing the build dependencies above, install your **Developer ID
Application** certificate and its private key in Keychain. Copy the example
configuration and set `IDENTITY` to the full name reported by
`security find-identity -v -p codesigning`.

```sh
cp packaging/mac/signing.env.example packaging/mac/signing.env
```

For a Developer ID-signed local build, run:

```sh
packaging/mac/build-and-sign.sh
```

For a notarized build, [create a local notary profile](packaging/mac/setup_notary_profile.md)
and set `NOTARY_PROFILE` in `packaging/mac/signing.env` to that profile's name.
Then run:

```sh
packaging/mac/build-and-sign.sh --notarize
```

The script prints the new `dist/macos-release-*` directory containing the
signed app and ZIP. With `--notarize`, it submits a ZIP to Apple, staples
and validates the ticket on the app, and creates the release ZIP from the
stapled app. The local configuration file is ignored by Git. Apple credentials
stay in Keychain. [Apple notarization guide](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution)

### Windows

From the repository root in PowerShell, run:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r packaging/requirements-build.txt
.\.venv\Scripts\python.exe -m PyInstaller packaging/PiezoIRCapture.spec
```

Open `Piezo IR Capture.exe` inside `dist\Piezo IR Capture` for natural-playing
capture. Keep the entire folder together when moving or sharing the build.
To open mechanical sweep capture, run:

```powershell
& ".\dist\Piezo IR Capture\Piezo IR Capture.exe" --sweep
```

## Capture an IR from natural guitar playing

From the repository root, activate your Python virtual environment and run:

```sh
python -m pip install -r dsp/requirements-capture.txt
python -m dsp.capture_app
```

The app uses Tkinter for its window. On macOS, allow microphone access for
the app or terminal that launches Python if prompted.

1. In **Recordings**, select **Fingerstyle** and either record two interface
   inputs or import a synchronized pair of mono WAVs. You can also import a
   stereo WAV with pickup on the left and mic on the right. Repeat for
   **Strumming**. Use the same guitar, mic placement, and gains throughout.
   Aim for about three minutes per take with varied strings, positions, and
   dynamics. Shorter takes work too. Recording sends no audio output.
2. Optionally record a **Noise floor** take with the same gains and no playing.
   The app uses it for frequency-dependent regularization and SNR estimates.
3. In **Generate IRs**, enter the instrument and mic details and generate the
   **Fingerstyle**, **Strumming**, and **Universal** IRs. Use **Diagnostics**
   to inspect the spectral coverage, transfer magnitude and phase, coherence,
   regularization, and SNR. **Export Session** saves three mono float32 IRs,
   synchronized stereo takes, the complex spectral estimates, and JSON metadata.
4. For a comparison, load two separate performances into **Test fingerstyle**
   and **Test strumming**. In **Validation**, evaluate the three IRs on both
   holdouts against the dry pickup baseline. Select a processed row to audition
   or export its audio. Install `librosa==0.11.0` in the venv if you want the
   optional MFCC/DTW metric.

The default H1 estimator uses 8,192-sample Hann windows with 75% overlap at the
recording's native rate. A longer IR setting increases the actual analysis
window to at least twice the requested IR length. The Universal filter pools
phase-aligned cross-power and pickup auto-power. **Style balanced** normalizes
each style's spectra by its pickup energy before applying the style weights.
**Energy weighted** retains the influence of recording energy and window count.
Neither mode independently normalizes the pickup and mic.

Measured phase removes the estimated integer channel lag and retains a short
causal lead-in to preserve energy around the aligned onset. Set **Delay
(samples)** manually if automatic alignment misidentifies the onset. The
alternative ACDW-style, Wiener-style, and inverse baselines use the same
windowed observations and are separate from the original MQP research scripts.
ACDW-style uses minimum phase. Validation aligns each prediction by a bounded
timing shift for metrics and preserves recorded gains. Keep the test performances
out of any setting selection if you intend to report them as final holdouts.

## Capture with a mechanical exciter

The original sweep workflow remains available:

```sh
python -m dsp.capture_app --sweep
```

1. Connect the guitar's piezo output to an interface instrument input and the
   microphone through its appropriate preamp or power supply to a separate input.
   Connect a spare interface line output to the amplifier that drives the guitar's
   contact exciter. Turn the exciter amp down and disable interface and DAW
   monitoring to that output before starting.
2. Select the interface and assign the two input channels and the exciter output.
   Use the same physical interface for input and output so playback and capture
   share a clock. Select the interface's sample rate.
3. Choose a full-range logarithmic, guitar-range logarithmic, or full-range linear
   sweep and a duration of 3, 5, or 10 seconds. Start at a low output level
   (the default is −30 dBFS), then adjust the exciter amp and input gains as needed.
4. Click **Capture IR**, then **Save IR WAV…** to export the mono transfer IR.
   **Save Take WAV…** saves the synchronized recordings with piezo on the left
   and microphone on the right for comparison or reprocessing.

The app sends only the sweep to the selected output, with a brief lead-in and
time for the guitar to decay. It checks for clipping, weak signals, and dropped
audio before computing the IR. Save a take before capturing another if you want
to keep both. For comparing mics, keep the same guitar, pickup, sweep profile,
exciter placement, and gain settings where practical.

## Create a guitar IR

From the repository root, with your Python virtual environment active, install
the IR utility's dependencies:

```sh
python -m pip install -r dsp/requirements-ir.txt
```

To capture a new pair, play an excitation WAV from `dsp/excitation_tones/`
through a contact exciter near the guitar bridge. Record the piezo pickup and
microphone simultaneously on separate tracks through the same audio interface.
Export both tracks as mono WAVs from the same time range and sample rate. Keep
them aligned and leave headroom to avoid clipping.

Use the actual paths to the two recordings from a single take:

```sh
python -m dsp.create_ir --piezo path/to/piezo.wav --mic path/to/mic.wav -o guitar-ir.wav
```

If the take is a single two-channel WAV with piezo on the left and mic on the
right, use `--stereo path/to/take.wav` in place of `--piezo` and `--mic`.

The utility estimates an ACDW-style minimum-phase filter and writes a mono,
peak-normalized 32-bit float WAV at the recording's sample rate. It defaults to a
160 ms IR and a 5 ms cepstral window. Use `--ir-ms` to change the IR length or
`--cepstrum-ms` to adjust spectral smoothing. A shorter window gives a smoother
response. To audition the result, load the WAV in a convolver on a different
piezo performance and compare it with the mic track at matched playback levels.

### Quick-Start
Clone the repository:

```sh
git clone https://github.com/the-RAT-Lab/Piezo-IR-Capture.git
cd Piezo-IR-Capture
```

Create and activate a Python virtual environment:

```sh
python3 -m venv venv
source venv/bin/activate
```

Install the Python dependencies into the active environment:

```sh
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

#### Optional sandbox examples

Initialize the room impulse response submodule from the repository root:

```sh
git submodule update --init sandbox/assets/room-impulse-responses
```

To download the MIT room impulse responses used by the sandbox, install `wget`
and `unzip`, then run the download script from `sandbox/`:

```sh
cd sandbox
sh get_irs_for_ex.sh
cd ..
```

On macOS, the IR download script also requires `wget`. Install it with Homebrew
before running the script:

```sh
brew install wget
```

The optional `sandbox/convexample.py` demo also looks for a dry piano WAV at
`sandbox/assets/pianoNotes/wav/e1.wav`. Put a WAV there or edit the input path
in the script, then run the demo from `sandbox/`.


To build the C++ sandbox example with CMake, initialize its FFTConvolver
submodule from the repository root:

```sh
git submodule update --init sandbox/cpp_conv/FFTConvolver
cmake -S sandbox/cpp_conv -B sandbox/cpp_conv/build
cmake --build sandbox/cpp_conv/build
```

## Third-party notices

See [THIRD_PARTY.md](THIRD_PARTY.md) for dependency licenses and asset attribution.
