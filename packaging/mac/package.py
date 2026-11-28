#!/usr/bin/env python3
"""Build a Developer ID-signed macOS app and optionally notarize it."""
# Adapted from Puke Studio and contributors' AGPLv3 macOS packaging script.

import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[2]
ENTITLEMENTS = Path(__file__).with_name("entitlements.plist")
APP = "Piezo IR Capture.app"


def run(*args, capture=False, env=None):
    command = [str(arg) for arg in args]
    print("+ " + shlex.join(command), flush=True)
    return subprocess.run(
        command, check=True, text=True, env=env,
        stdout=subprocess.PIPE if capture else None,
    ).stdout


def zip_app(app, destination):
    run("ditto", "-c", "-k", "--keepParent", app, destination)


def notarize(app, work, profile):
    submission = work / "submission.zip"
    zip_app(app, submission)
    response = run(
        "xcrun", "notarytool", "submit", submission, "--keychain-profile", profile,
        "--wait", "--output-format", "json", capture=True,
    )
    print(response, flush=True)
    result = json.loads(response)
    if result.get("status") != "Accepted":
        if result.get("id"):
            run("xcrun", "notarytool", "log", result["id"], "--keychain-profile", profile)
        raise RuntimeError("Apple did not accept the notarization submission.")
    run("xcrun", "stapler", "staple", app)
    run("xcrun", "stapler", "validate", app)


def package(identity, profile):
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".macos-build-", dir=dist) as temporary:
        work = Path(temporary)
        env = {**os.environ, "PIEZO_CODESIGN_IDENTITY": identity}
        run(
            sys.executable, "-m", "PyInstaller", "--distpath", work / "dist",
            "--workpath", work / "build", ROOT / "packaging/PiezoIRCapture.spec",
            env=env,
        )
        app = work / "dist" / APP
        # PyInstaller signs the bundled native code with the same Developer ID.
        # Apply the audio-input entitlement to the app executable.
        run(
            "codesign", "--force", "--timestamp", "--options", "runtime",
            "--entitlements", ENTITLEMENTS, "--sign", identity, app,
        )
        run("codesign", "--verify", "--deep", "--strict", "--verbose=2", app)
        if profile:
            notarize(app, work, profile)

        archive = work / "Piezo IR Capture.zip"
        zip_app(app, archive)
        release = work / "release"
        release.mkdir()
        shutil.move(app, release / APP)
        shutil.move(archive, release / archive.name)
        output = dist / work.name.replace(".macos-build-", "macos-release-", 1)
        release.rename(output)
        return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--notarize", action="store_true",
                        help="submit to Apple and staple the ticket using NOTARY_PROFILE")
    args = parser.parse_args()
    if sys.platform != "darwin":
        parser.error("macOS is required")
    identity = os.environ.get("IDENTITY", "")
    if not identity.startswith("Developer ID Application: "):
        parser.error("Set IDENTITY to the full Developer ID Application identity in signing.env or the environment.")
    profile = os.environ.get("NOTARY_PROFILE", "").strip() if args.notarize else ""
    if args.notarize and not profile:
        parser.error("Set NOTARY_PROFILE to an existing notarytool Keychain profile.")
    try:
        output = package(identity, profile)
    except subprocess.CalledProcessError as error:
        if error.stdout:
            print(error.stdout, file=sys.stderr)
        parser.exit(1, f"Packaging failed: {error}\n")
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Packaging failed: {error}\n")
    print(f"Release files: {output}")


if __name__ == "__main__":
    main()
