import os
import sys
from pathlib import Path

root = Path(SPECPATH).parent
assets = root / "assets"
iconset = assets / "PiezoIRCapture.iconset"
name = "Piezo IR Capture"
macos = sys.platform == "darwin"
signing_identity = (os.environ.get("PIEZO_CODESIGN_IDENTITY") or None) if macos else None

a = Analysis(
    [str(root / "packaging" / "launch_capture.py")],
    pathex=[str(root)],
    datas=[
        (str(iconset / "icon_32x32.png"), "assets/PiezoIRCapture.iconset"),
        (str(iconset / "icon_32x32@2x.png"), "assets/PiezoIRCapture.iconset"),
        (str(assets / "rat.png"), "assets"),
    ],
    hooksconfig={"matplotlib": {"backends": ["TkAgg"]}},
    excludes=["librosa"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name=name,
    console=False,
    icon=None if macos else str(iconset / "icon_256x256.png"),
    codesign_identity=signing_identity,
    upx=False,
)
dist = COLLECT(exe, a.binaries, a.datas, name=name, upx=False)

if macos:
    app = BUNDLE(
        dist,
        name=f"{name}.app",
        icon=str(assets / "PiezoIRCapture.icns"),
        bundle_identifier="org.theratlab.piezoircapture",
        info_plist={
            "NSMicrophoneUsageDescription": "Piezo IR Capture records pickup and microphone signals to create impulse responses.",
        },
    )
