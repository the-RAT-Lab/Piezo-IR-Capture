import os
import sys
from pathlib import Path
from runpy import run_path

root = Path(SPECPATH).parent
assets = root / "assets"
iconset = assets / "PiezoIRCapture.iconset"
name = "Piezo IR Capture"
version = run_path(str(root / "dsp" / "version.py"))["__version__"]
macos = sys.platform == "darwin"
signing_identity = (os.environ.get("PIEZO_CODESIGN_IDENTITY") or None) if macos else None

windows_version = None
if sys.platform == "win32":
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo,
    )

    version_tuple = (*map(int, version.split(".")), 0)
    windows_version = VSVersionInfo(
        ffi=FixedFileInfo(filevers=version_tuple, prodvers=version_tuple, mask=0x3F, flags=0,
                          OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
        kids=[
            StringFileInfo([StringTable("040904B0", [
                StringStruct("FileDescription", name),
                StringStruct("FileVersion", version),
                StringStruct("ProductName", name),
                StringStruct("ProductVersion", version),
                StringStruct("OriginalFilename", f"{name}.exe"),
            ])]),
            VarFileInfo([VarStruct("Translation", [0x0409, 1200])]),
        ],
    )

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
    version=windows_version,
    upx=False,
)
dist = COLLECT(exe, a.binaries, a.datas, name=name, upx=False)

if macos:
    app = BUNDLE(
        dist,
        name=f"{name}.app",
        icon=str(assets / "PiezoIRCapture.icns"),
        bundle_identifier="org.theratlab.piezoircapture",
        version=version,
        info_plist={
            "CFBundleVersion": version,
            "NSMicrophoneUsageDescription": "Piezo IR Capture records pickup and microphone signals to create impulse responses.",
        },
    )
