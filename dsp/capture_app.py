"""Standalone desktop app for creating guitar transfer IRs."""

import argparse
from queue import Empty, Queue
from threading import Event, Thread
import tkinter as tk
from tkinter import messagebox, ttk

from scipy.io import wavfile
import sounddevice as sd

from .app_branding import add_title
from .app_dialogs import FileDialogs
from .version import __version__
from .lib.live_capture import CaptureSettings, SWEEPS, record_transfer


class CaptureApp:
    def __init__(self, root):
        self.root = root
        self.dialogs = FileDialogs()
        root.title("Piezo IR Capture")
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.columnconfigure(0, weight=1)

        self.cancel = Event()
        self.results = Queue()
        self.capture = None
        self.busy = False
        self.closing = False
        self.inputs = {}
        self.outputs = {}
        self.status = tk.StringVar(value="Connect an interface and select the input and output devices.")
        self.detail = tk.StringVar(value="No take captured yet.")

        panel = ttk.Frame(root, padding=22)
        panel.grid(sticky="nsew")
        panel.columnconfigure(0, weight=1)
        add_title(panel, 22).grid(sticky="w")
        ttk.Label(panel, text="Record one piezo input and one mic input while the exciter plays a sweep.",
                  wraplength=560).grid(sticky="w", pady=(4, 16))

        routing = ttk.LabelFrame(panel, text="Interface routing", padding=10)
        routing.grid(sticky="ew")
        routing.columnconfigure(1, weight=1)
        self.input_device = self.field(routing, 0, "Input device")
        self.piezo = self.field(routing, 1, "Piezo input", width=10)
        self.mic = self.field(routing, 2, "Mic input", width=10)
        self.output_device = self.field(routing, 3, "Output device")
        self.output = self.field(routing, 4, "Exciter output", width=10)
        self.refresh = ttk.Button(routing, text="Refresh devices", command=self.refresh_devices)
        self.refresh.grid(row=4, column=2, padx=(8, 0))
        self.input_device.bind("<<ComboboxSelected>>", self.update_input_channels)
        self.output_device.bind("<<ComboboxSelected>>", self.update_output_channels)

        sweep = ttk.LabelFrame(panel, text="Sweep", padding=10)
        sweep.grid(sticky="ew", pady=(12, 0))
        sweep.columnconfigure(1, weight=1)
        self.sweep = self.field(sweep, 0, "Profile", tuple(SWEEPS), next(iter(SWEEPS)))
        self.seconds = self.field(sweep, 1, "Duration (seconds)", (3, 5, 10), 5, width=10)
        self.rate = self.field(sweep, 2, "Sample rate (Hz)", (44100, 48000, 88200, 96000), 48000, width=10)
        ttk.Label(sweep, text="Output level (dBFS)").grid(row=3, column=0, sticky="w", pady=3)
        self.level = ttk.Spinbox(sweep, from_=-60, to=-6, increment=3, width=10)
        self.level.set(-30)
        self.level.grid(row=3, column=1, sticky="w")
        ttk.Label(sweep, text="Start with the exciter amp turned down and input monitoring off.",
                  wraplength=530).grid(row=4, column=0, columnspan=3, sticky="w", pady=(8, 0))

        buttons = ttk.Frame(panel)
        buttons.grid(sticky="ew", pady=(15, 8))
        self.start = ttk.Button(buttons, text="Capture IR", command=self.start_capture)
        self.stop = ttk.Button(buttons, text="Cancel", command=self.cancel_capture)
        self.save_ir = ttk.Button(buttons, text="Save IR WAV…", command=lambda: self.save(False))
        self.save_take = ttk.Button(buttons, text="Save Take WAV…", command=lambda: self.save(True))
        for button in (self.start, self.stop, self.save_ir, self.save_take):
            button.pack(side="left", padx=(0, 8))
        self.progress = ttk.Progressbar(panel, mode="indeterminate")
        self.progress.grid(sticky="ew")
        ttk.Label(panel, textvariable=self.status, wraplength=550).grid(sticky="w", pady=(8, 2))
        ttk.Label(panel, textvariable=self.detail, wraplength=550).grid(sticky="w")
        self.selectors = (self.input_device, self.piezo, self.mic, self.output_device,
                          self.output, self.sweep, self.seconds, self.rate)
        self.refresh_devices()
        root.update_idletasks()
        root.minsize(root.winfo_reqwidth(), root.winfo_reqheight())

    @staticmethod
    def field(frame, row, label, values=(), default="", width=None):
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", padx=(0, 12), pady=3)
        box = ttk.Combobox(frame, state="readonly", values=values, width=width or 36)
        box.set(default)
        box.grid(row=row, column=1, sticky="w" if width else "ew", pady=3)
        return box

    def refresh_devices(self):
        self.inputs.clear()
        self.outputs.clear()
        try:
            for index, device in enumerate(sd.query_devices()):
                name = f"{device['name']} [{index}]"
                if device["max_input_channels"] >= 2:
                    self.inputs[name] = (index, device["max_input_channels"])
                if device["max_output_channels"] >= 1:
                    self.outputs[name] = (index, device["max_output_channels"])
        except sd.PortAudioError as error:
            self.status.set(f"Could not enumerate audio devices: {error}")
        else:
            if not self.inputs or not self.outputs:
                self.status.set("A two-input audio device and an output are required. Connect the interface and refresh.")
            else:
                self.status.set("Select the interface input and the output connected to the exciter.")

        for box, devices in ((self.input_device, self.inputs), (self.output_device, self.outputs)):
            box.configure(values=tuple(devices))
            if box.get() not in devices:
                box.set("")
        self.update_input_channels()
        self.update_output_channels()

    @staticmethod
    def set_channels(box, count, default):
        values = tuple(str(n) for n in range(1, count + 1))
        box.configure(values=values)
        if box.get() not in values:
            box.set(str(default) if default <= count else "")

    def update_input_channels(self, _event=None):
        count = self.inputs.get(self.input_device.get(), (None, 0))[1]
        self.set_channels(self.piezo, count, 1)
        self.set_channels(self.mic, count, 2)
        self.update_controls()

    def update_output_channels(self, _event=None):
        count = self.outputs.get(self.output_device.get(), (None, 0))[1]
        self.set_channels(self.output, count, 1)
        self.update_controls()

    def update_controls(self):
        ready = self.input_device.get() in self.inputs and self.output_device.get() in self.outputs
        self.start.state(["!disabled" if ready and not self.busy else "disabled"])
        self.stop.state(["!disabled" if self.busy and not self.cancel.is_set() else "disabled"])
        for button in (self.save_ir, self.save_take):
            button.state(["!disabled" if self.capture is not None and not self.busy else "disabled"])
        self.refresh.state(["disabled" if self.busy else "!disabled"])
        for selector in self.selectors:
            selector.configure(state="disabled" if self.busy else "readonly")
        self.level.configure(state="disabled" if self.busy else "normal")

    def start_capture(self):
        try:
            try:
                level = float(self.level.get())
            except ValueError:
                raise ValueError("Enter a sweep level between −60 and −6 dBFS.") from None
            settings = CaptureSettings(
                self.inputs[self.input_device.get()][0], self.outputs[self.output_device.get()][0],
                int(self.piezo.get()), int(self.mic.get()), int(self.output.get()), int(self.rate.get()),
                self.sweep.get(), int(self.seconds.get()), level,
            )
        except ValueError as error:
            self.status.set(str(error))
            return
        self.cancel.clear()
        self.busy = True
        self.update_controls()
        self.status.set(f"Capturing and building the IR. Sweep routed to output {settings.output_channel}.")
        self.progress.start(15)
        Thread(target=self.capture_worker, args=(settings,), daemon=True).start()
        self.root.after(50, self.poll_capture)

    def capture_worker(self, settings):
        try:
            self.results.put((record_transfer(settings, self.cancel), None))
        except Exception as error:
            self.results.put((None, str(error)))

    def poll_capture(self):
        try:
            result, error = self.results.get_nowait()
        except Empty:
            self.root.after(50, self.poll_capture)
            return
        if self.closing:
            self.root.destroy()
            return
        self.progress.stop()
        self.busy = False
        if self.cancel.is_set():
            self.status.set("Capture cancelled.")
        elif error is not None:
            self.status.set(error)
        else:
            self.capture = result
            self.status.set("Capture complete. Save the IR WAV or the original two-channel take.")
            piezo, mic = result.peak_db
            self.detail.set(f"Last successful take: {result.sample_rate:,} Hz · input peaks "
                            f"piezo {piezo:.1f} dBFS, mic {mic:.1f} dBFS")
        self.update_controls()

    def cancel_capture(self):
        self.cancel.set()
        self.status.set("Stopping capture…")
        self.update_controls()

    def close(self):
        if self.busy:
            self.closing = True
            self.cancel_capture()
        else:
            self.root.destroy()

    def save(self, raw):
        result = self.capture
        path = self.dialogs.save_wav(
            parent=self.root, defaultextension=".wav", filetypes=[("WAV audio", "*.wav")],
            initialfile="piezo-mic-take.wav" if raw else "guitar-ir.wav",
        )
        if path:
            try:
                wavfile.write(path, result.sample_rate, result.recording if raw else result.ir)
            except (OSError, ValueError) as error:
                messagebox.showerror("Could not save WAV", str(error), parent=self.root)
            else:
                self.status.set(f"Saved {path}")


def main():
    parser = argparse.ArgumentParser(description="Capture a guitar pickup-to-microphone impulse response.")
    parser.add_argument("--version", action="version", version=f"Piezo IR Capture {__version__}")
    parser.add_argument("--sweep", action="store_true", help="open the mechanical-exciter capture workflow")
    args = parser.parse_args()
    root = tk.Tk()
    if args.sweep:
        CaptureApp(root)
    else:
        from .natural_app import NaturalApp

        NaturalApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
