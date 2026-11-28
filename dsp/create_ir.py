"""Create a mono guitar transfer IR from a synchronized piezo and mic take."""

import argparse
from pathlib import Path

from scipy.io import wavfile

from .lib.audio_wav import load_wav
from .lib.transfer_ir import estimate_ir


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--piezo", type=Path, help="mono piezo WAV (requires --mic)")
    source.add_argument("--stereo", type=Path, help="two-channel WAV: left piezo, right mic")
    parser.add_argument("--mic", type=Path, help="mono mic WAV from the same take")
    parser.add_argument("--output", "-o", type=Path, required=True, help="new IR WAV path")
    parser.add_argument("--ir-ms", type=float, default=160.0, help="IR duration in ms (default: 160)")
    parser.add_argument("--cepstrum-ms", type=float, default=5.0,
                        help="cepstral window in ms (default: 5, shorter is smoother)")
    args = parser.parse_args(argv)
    if bool(args.piezo) != bool(args.mic):
        parser.error("use --piezo and --mic together, or use --stereo on its own")

    try:
        if args.stereo:
            rate, samples = load_wav(args.stereo)
            if samples.ndim != 2 or samples.shape[1] != 2:
                raise ValueError("--stereo requires exactly two channels: left piezo, right mic")
            piezo, mic = samples.T
        else:
            rate, piezo = load_wav(args.piezo)
            mic_rate, mic = load_wav(args.mic)
            if rate != mic_rate:
                raise ValueError("piezo and mic must have the same sample rate")

        ir = estimate_ir(piezo, mic, rate, ir_ms=args.ir_ms, cepstrum_ms=args.cepstrum_ms)
        with args.output.open("xb") as output:
            wavfile.write(output, rate, ir)
    except (ValueError, OSError, EOFError) as error:
        parser.error(str(error))

    print(f"Wrote {args.output} ({len(ir)} samples at {rate} Hz, mono float32)")


if __name__ == "__main__":
    main()
