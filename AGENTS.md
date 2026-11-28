# Piezo-IR-Capture development guide

## Project layout

- `dsp/capture_app.py` is the Tkinter entry point. It opens `dsp/natural_app.py` by default and handles mechanical sweep capture with `--sweep`.
- `dsp/create_ir.py` generates an IR from WAV files without a GUI. `dsp/lib/` contains shared audio I/O, capture, estimation, and validation code. The app regression tests are in `dsp/tests/`.
- `dsp/main.py`, the notebooks, and `sandbox/` contain research scripts and examples. Keep the capture app and IR CLI runnable from a plain clone with their own requirements. The Git submodules are for optional sandbox examples.

## Setup and verification

Run commands from the repository root in a Python virtual environment. Install `dsp/requirements-capture.txt` for the app and tests, or `dsp/requirements-ir.txt` for the CLI alone. The GUI requires a Python installation with Tkinter.

```sh
python -m pip install -r dsp/requirements-capture.txt
python -m unittest discover -s dsp/tests
python -m dsp.create_ir --help
```

For GUI changes, smoke-test `python -m dsp.capture_app` and `python -m dsp.capture_app --sweep`. The test suite uses synthetic signals and mocks live audio I/O. Report live hardware checks separately if performed. For changes to `sandbox/cpp_conv/`, follow the README's CMake build steps and run `convolutionHell` from the build directory so it can find its input WAVs.

## Changes to audio and dependencies

- Preserve the pickup-to-microphone signal direction. In synchronized stereo takes, the left channel is pickup and the right channel is microphone. Use the shared WAV loader for the supported PCM and float formats.
- Preserve sample alignment and relative channel gain when processing paired recordings. Keep validation holdouts separate from IR estimation. Natural-playing capture records input only. Sweep capture sends the excitation signal to the selected output.
- Keep dependencies in the manifest for the workflow that uses them. Leave virtual environments, generated build files, downloaded datasets, large experiment outputs, and `.DS_Store` files out of Git. Keep notebook outputs cleared unless an output is part of the requested change.
- When adding or updating vendored code, submodules, dependencies, or third-party assets, preserve the upstream notices and update [THIRD_PARTY.md](THIRD_PARTY.md).
