"""File dialogs with separate, per-user import and export locations."""

import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from tkinter import filedialog


def preferences_path():
    if sys.platform == "darwin":
        directory = Path.home() / "Library" / "Application Support"
    elif sys.platform == "win32":
        directory = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    else:
        directory = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return directory / "Piezo-IR" / "directories.json"


class FileDialogs:
    def __init__(self, path=None):
        self.path = path if path is not None else preferences_path()
        self.directories = self.read()

    def read(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def open_wav(self, **options):
        return self.choose(filedialog.askopenfilename, "import", **options)

    def save_wav(self, **options):
        return self.choose(filedialog.asksaveasfilename, "export", **options)

    def export_folder(self, **options):
        return self.choose(filedialog.askdirectory, "export", is_folder=True, **options)

    def choose(self, dialog, direction, *, is_folder=False, **options):
        directory = self.directories.get(direction)
        if isinstance(directory, str) and directory and Path(directory).is_dir():
            options["initialdir"] = directory
        selection = dialog(**options)
        if selection:
            path = Path(selection).absolute()
            self.directories[direction] = str(path if is_folder else path.parent)
            self.save(direction)
        return selection

    def save(self, direction):
        temporary = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            data = self.read()
            data[direction] = self.directories[direction]
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent, delete=False) as stream:
                temporary = Path(stream.name)
                json.dump(data, stream)
            temporary.replace(self.path)
        except OSError:
            # Keep the selection available in memory even if settings cannot be written.
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass
