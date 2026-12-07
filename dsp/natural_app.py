"""Desktop workflow for natural-playing capture, analysis, and comparison."""

from dataclasses import replace
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Event, Thread
import tkinter as tk
from tkinter import messagebox, ttk

import numpy as np
from scipy.io import wavfile
import sounddevice as sd

from .app_branding import add_title
from .app_dialogs import FileDialogs
from .lib.natural_ir import Analysis, IR_LENGTHS, IR_NAMES, METHODS, STYLES, analyze
from .lib.natural_session import check_holdouts, export_measurement, import_take, record_playing, render, validate


HOLDOUTS = ("Test fingerstyle", "Test strumming")
NOISE = "Noise floor"
ROLES = (*STYLES, NOISE, *HOLDOUTS)
WAV = [("WAV audio", "*.wav")]


class NaturalApp:
    def __init__(self, root):
        self.root = root
        self.dialogs = FileDialogs()
        root.title("Piezo IR · Natural Playing")
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        self.takes = {}
        self.measurement = None
        self.measurements = {}
        self.comparisons = []
        self.devices = {}
        self.actions = []
        self.jobs = SimpleQueue()
        self.stop = Event()
        self.cancel = Event()
        self.busy = False
        self.capture_active = False
        self.closing = False
        self.status = tk.StringVar(value="Load or record separate fingerstyle and strumming performances.")
        self.selection = tk.StringVar(value=ROLES[0])
        self.all_methods = tk.BooleanVar(value=True)
        self.mfcc = tk.BooleanVar(value=False)

        frame = ttk.Frame(root, padding=16)
        frame.grid(sticky="nsew")
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(1, weight=1)
        add_title(frame, 20).grid(sticky="w", pady=(0, 10))
        tabs = ttk.Notebook(frame)
        tabs.grid(sticky="nsew")
        takes = ttk.Frame(tabs, padding=12)
        processing = ttk.Frame(tabs, padding=12)
        validation = ttk.Frame(tabs, padding=12)
        tabs.add(takes, text="Recordings")
        tabs.add(processing, text="Generate IRs")
        tabs.add(validation, text="Validation")
        self.build_recordings(takes)
        self.build_processing(processing)
        self.build_validation(validation)
        ttk.Label(frame, textvariable=self.status, wraplength=770).grid(sticky="ew", pady=(10, 0))
        self.refresh_devices()
        self.update_actions()
        root.update_idletasks()
        root.minsize(785, 470)

    def button(self, parent, text, command, enabled=lambda: True):
        button = ttk.Button(parent, text=text, command=command)
        button.pack(side="left", padx=(0, 6))
        self.actions.append((button, enabled))
        return button

    @staticmethod
    def row(frame, **kwargs):
        row = ttk.Frame(frame)
        row.pack(fill="x", **kwargs)
        return row

    @staticmethod
    def field(frame, label, var, values=None, width=10):
        ttk.Label(frame, text=label).pack(side="left", padx=(0, 5))
        if values is None:
            widget = ttk.Entry(frame, textvariable=var, width=width)
        else:
            widget = ttk.Combobox(frame, textvariable=var, values=values, width=width, state="readonly")
        widget.pack(side="left", padx=(0, 12))
        return widget

    def build_recordings(self, tab):
        ttk.Label(tab, text="Use one interface and one shared clock. Keep mic placement and gains fixed.",
                  wraplength=720).pack(anchor="w", pady=(0, 7))
        self.take_table = ttk.Treeview(tab, columns=("role", "take"), show="headings", height=len(ROLES), selectmode="browse")
        for column, label, width in (("role", "Role", 140), ("take", "Loaded take", 560)):
            self.take_table.heading(column, text=label)
            self.take_table.column(column, width=width, stretch=column == "take")
        for role in ROLES:
            self.take_table.insert("", "end", iid=role, values=(role, "—"))
        self.take_table.selection_set(ROLES[0])
        self.take_table.bind("<<TreeviewSelect>>", self.select_role)
        self.take_table.pack(fill="x")
        row = self.row(tab, pady=(8, 3))
        self.button(row, "Import 2 Mono WAVs…", lambda: self.load(False))
        self.button(row, "Import Stereo WAV…", lambda: self.load(True))
        self.button(row, "Save Take WAV…", self.save_take, lambda: self.selection.get() in self.takes)
        self.button(row, "Clear Take", self.clear_take, lambda: self.selection.get() in self.takes)
        ttk.Label(tab, text="Stereo WAV channel order: left = piezo pickup, right = microphone.",
                  wraplength=720).pack(anchor="w", pady=(0, 10))

        routing = ttk.LabelFrame(tab, text="Live recording", padding=8)
        routing.pack(fill="x")
        self.device = tk.StringVar()
        self.pickup = tk.StringVar(value="1")
        self.mic = tk.StringVar(value="2")
        self.rate = tk.StringVar(value="48000")
        row = self.row(routing)
        self.device_box = self.field(row, "Input device", self.device, (), width=34)
        self.button(row, "Refresh", self.refresh_devices)
        row = self.row(routing, pady=(6, 0))
        self.field(row, "Pickup ch.", self.pickup, width=4)
        self.field(row, "Mic ch.", self.mic, width=4)
        self.field(row, "Rate", self.rate, (44100, 48000, 88200, 96000), width=8)
        self.button(row, "Record", self.start_recording, lambda: self.device.get() in self.devices)
        self.stop_button = ttk.Button(row, text="Stop & Keep", command=self.stop.set, state="disabled")
        self.stop_button.pack(side="left")
        self.device_box.bind("<<ComboboxSelected>>", lambda _: self.update_actions())
        ttk.Label(routing, text="Select the take’s role above, press Record, then play. Capture sends no audio output.",
                  wraplength=700).pack(anchor="w", pady=(6, 0))

    def build_processing(self, tab):
        self.fields = {}
        defaults = Analysis()
        sections = (
            (("method", "Estimator", METHODS, 17), ("phase", "Phase", ("Measured", "Minimum"), 10),
             ("ir_length", "IR samples", IR_LENGTHS, 8)),
            (("fft_size", "Analysis FFT", (2048, 4096, 8192, 16384, 32768), 8),
             ("window", "Window", ("hann", "hamming", "blackman"), 9), ("overlap", "Overlap", None, 6)),
            (("floor_db", "Floor (dB)", None, 6), ("max_gain_db", "Max gain (dB)", None, 6),
             ("delay_samples", "Delay (samples)", None, 8)),
            (("pooling", "Universal pooling", ("Style balanced", "Energy weighted"), 16),
             ("fingerstyle_weight", "Fingerstyle weight", None, 6)),
        )
        for section in sections:
            row = self.row(tab, pady=(0, 7))
            for key, label, values, width in section:
                var = tk.StringVar(value="Auto" if key == "delay_samples" else str(getattr(defaults, key)))
                self.fields[key] = var
                self.field(row, label, var, values, width)
        self.metadata = {}
        for labels in (("Guitar", "Pickup"), ("Microphone", "Position")):
            row = self.row(tab, pady=(4, 0))
            for label in labels:
                var = tk.StringVar()
                self.metadata[label.lower()] = var
                self.field(row, label, var, width=24)
        ttk.Label(tab, text="Overlap and weight are fractions. Auto delay estimates the pickup-to-mic lag.",
                  wraplength=720).pack(anchor="w", pady=(9, 3))
        row = self.row(tab, pady=(4, 8))
        self.button(row, "Generate Three IRs", self.generate, lambda: all(style in self.takes for style in STYLES))
        self.button(row, "Diagnostics…", self.diagnostics, lambda: self.measurement is not None)
        self.button(row, "Export Session…", self.export, lambda: self.measurement is not None)
        self.summary = tk.StringVar(value="No IRs generated.")
        ttk.Label(tab, textvariable=self.summary, wraplength=720).pack(anchor="w")

    def build_validation(self, tab):
        ttk.Label(tab, text="Load independent fingerstyle and strumming takes in Recordings. Lower error is better.",
                  wraplength=720).pack(anchor="w", pady=(0, 8))
        row = self.row(tab, pady=(0, 5))
        self.button(row, "Evaluate Holdouts", self.evaluate,
                    lambda: self.measurement is not None and all(role in self.takes for role in HOLDOUTS))
        ttk.Checkbutton(row, text="Compare all estimators", variable=self.all_methods).pack(side="left", padx=6)
        ttk.Checkbutton(row, text="MFCC/DTW (optional)", variable=self.mfcc).pack(side="left")
        row = self.row(tab, pady=(0, 5))
        self.button(row, "Audition Dry / IR / Mic…", self.audition, lambda: bool(self.comparisons))
        self.button(row, "Export Comparisons…", self.export, lambda: bool(self.comparisons))
        table = ttk.Frame(tab)
        table.pack(fill="both", expand=True)
        cols = ("method", "ir", "style", "nmse", "spectral", "mfcc")
        self.comparison_table = ttk.Treeview(table, columns=cols, show="headings", height=9, selectmode="browse")
        for column, label, width in zip(cols, ("Estimator", "IR", "Validation take", "NMSE dB", "Spectrum dB", "MFCC/DTW"),
                                        (126, 100, 125, 96, 105, 94)):
            self.comparison_table.heading(column, text=label)
            self.comparison_table.column(column, width=width, stretch=True)
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.comparison_table.yview)
        self.comparison_table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.comparison_table.pack(side="left", fill="both", expand=True)

    def update_actions(self):
        for button, enabled in self.actions:
            button.state(["!disabled" if not self.busy and enabled() else "disabled"])
        self.stop_button.state(["!disabled" if self.capture_active else "disabled"])

    def select_role(self, _event=None):
        selected = self.take_table.selection()
        if selected:
            self.selection.set(selected[0])
            self.update_actions()

    def refresh_devices(self):
        try:
            self.devices = {f"{device['name']} [{index}]": (index, device["max_input_channels"])
                            for index, device in enumerate(sd.query_devices()) if device["max_input_channels"] >= 2}
        except sd.PortAudioError as error:
            self.status.set(str(error))
            self.devices = {}
        self.device_box.configure(values=tuple(self.devices))
        if self.device.get() not in self.devices:
            self.device.set("")
        self.update_actions()

    def work(self, message, function, on_success, *, capture=False):
        self.busy = True
        self.capture_active = capture
        self.status.set(message)
        self.update_actions()

        def run():
            try:
                self.jobs.put((function(), None))
            except Exception as error:
                self.jobs.put((None, str(error)))

        def poll():
            try:
                result, error = self.jobs.get_nowait()
            except Empty:
                self.root.after(65, poll)
                return
            self.busy = self.capture_active = False
            if self.closing:
                self.root.destroy()
                return
            if error is not None:
                self.status.set(error)
            else:
                on_success(result)
            self.update_actions()

        Thread(target=run, daemon=True).start()
        self.root.after(65, poll)

    def put_take(self, role, take):
        self.takes[role] = take
        source = " / ".join(Path(name).name for name in take.sources)
        self.take_table.item(role, values=(role, f"{take.rate:,} Hz · {len(take.audio) / take.rate:.1f} s · {source}"))
        self.invalidate(role)
        self.status.set(f"{role} take ready.")

    def invalidate(self, role):
        self.measurements.clear()
        self.show_comparisons([])
        if role not in HOLDOUTS:
            self.measurement = None
            self.summary.set("Generate IRs from the current takes.")

    def load(self, stereo):
        role = self.selection.get()
        pickup = self.dialogs.open_wav(
            parent=self.root, title="Stereo WAV (left pickup, right mic)" if stereo else "Pickup WAV",
            filetypes=WAV,
        )
        if not pickup:
            return
        paths = (pickup,)
        if not stereo:
            mic = self.dialogs.open_wav(parent=self.root, title="Microphone WAV", filetypes=WAV)
            if not mic:
                return
            paths += (mic,)
        self.work(f"Loading {role.lower()}…", lambda: import_take(paths), lambda take: self.put_take(role, take))

    def start_recording(self):
        role = self.selection.get()
        device, channels = self.devices[self.device.get()]
        try:
            pickup, mic, rate = int(self.pickup.get()), int(self.mic.get()), int(self.rate.get())
            if not 1 <= min(pickup, mic) < max(pickup, mic) <= channels:
                raise ValueError
        except ValueError:
            self.status.set(f"Choose two different input channels between 1 and {channels}.")
            return
        self.stop.clear()
        self.cancel.clear()
        self.work(f"Recording {role.lower()} on channels {pickup} and {mic}. Press Stop & Keep when finished.",
                  lambda: record_playing(device, pickup, mic, rate, self.stop, self.cancel),
                  lambda take: self.put_take(role, take), capture=True)

    def clear_take(self):
        role = self.selection.get()
        self.takes.pop(role)
        self.take_table.item(role, values=(role, "—"))
        self.invalidate(role)
        self.update_actions()

    def save_take(self):
        role = self.selection.get()
        take = self.takes[role]
        path = self.dialogs.save_wav(parent=self.root, filetypes=WAV, defaultextension=".wav",
                                     initialfile=f"{role.replace(' ', '_')}_take.wav")
        if path:
            self.work("Saving take…", lambda: wavfile.write(path, take.rate, take.audio),
                      lambda _: self.status.set(f"Saved {path}"))

    def generate(self):
        values = {k: v.get() for k, v in self.fields.items()}
        try:
            for key in ("fft_size", "ir_length"):
                values[key] = int(values[key])
            for key in ("overlap", "floor_db", "max_gain_db", "fingerstyle_weight"):
                values[key] = float(values[key])
            values["delay_samples"] = None if values["delay_samples"].strip().lower() == "auto" else int(values["delay_samples"])
            settings = Analysis(**values)
        except ValueError as error:
            self.status.set(str(error))
            return
        self.work("Estimating fingerstyle, strumming and universal IRs…",
                  lambda: analyze(self.training(), settings, self.takes.get(NOISE)), self.show_measurement)

    def training(self):
        return {style: self.takes[style] for style in STYLES}

    def holdouts(self):
        return {role: self.takes[role] for role in HOLDOUTS if role in self.takes}

    def show_measurement(self, result):
        self.measurement = result
        self.measurements = {result.settings.method: result}
        self.show_comparisons([])
        self.summary.set(f"{result.settings.method} · {result.rate:,} Hz · {result.settings.ir_length:,} taps · "
                         f"{result.settings.size:,}-sample analysis windows\n"
                         + "   ".join(f"{style}: {delay:+} samples removed" for style, delay in result.style_delays.items()))
        self.status.set("Three IRs ready. View diagnostics or export the session.")

    def evaluate(self):
        use_all, use_mfcc = self.all_methods.get(), self.mfcc.get()
        chosen = self.measurement
        training, holdouts, noise = self.training(), self.holdouts(), self.takes.get(NOISE)

        def run():
            check_holdouts(training, holdouts)
            measurements = {chosen.settings.method: chosen}
            if use_all:
                for method in METHODS:
                    if method not in measurements:
                        measurements[method] = analyze(training, replace(chosen.settings, method=method), noise)
            return measurements, validate(measurements, training, holdouts, use_mfcc)

        def show(result):
            self.measurements, rows = result
            self.show_comparisons(rows)
            self.status.set("Held-out comparisons ready. Select a processed row to audition.")

        self.work("Evaluating the two independent performances…", run, show)

    def show_comparisons(self, rows):
        self.comparisons = rows
        self.comparison_table.delete(*self.comparison_table.get_children())
        for i, row in enumerate(rows):
            mfcc = "—" if row.mfcc_distance is None else f"{row.mfcc_distance:.2f}"
            self.comparison_table.insert("", "end", iid=str(i), values=(
                row.method, row.ir, row.style, f"{row.prediction_error_db:.2f}", f"{row.spectral_error_db:.2f}", mfcc))

    def export(self):
        folder = self.dialogs.export_folder(parent=self.root, title="Choose a parent folder for the session")
        if folder:
            metadata = {key: var.get() for key, var in self.metadata.items()}
            self.work("Exporting recordings, IRs and analysis data…",
                      lambda: export_measurement(folder, self.measurement, metadata, self.training(), self.takes.get(NOISE),
                                                 self.comparisons, self.holdouts()),
                      lambda directory: self.status.set(f"Exported {directory}"))

    def diagnostics(self):
        from .natural_plots import show_diagnostics

        show_diagnostics(self.root, self.measurement)

    def audition(self):
        selected = self.comparison_table.selection()
        if not selected or self.comparisons[int(selected[0])].method == "Dry":
            self.status.set("Select a processed row in the validation table first.")
            return
        row = self.comparisons[int(selected[0])]
        take = self.takes[row.style]
        ir = self.measurements[row.method].transfers[row.ir].ir
        self.work("Rendering validation audio…", lambda: render(take, ir),
                  lambda processed: self.audition_window(row, take, processed))

    def audition_window(self, row, take, processed):
        window = tk.Toplevel(self.root)
        window.title("Validation audition")
        window.transient(self.root)
        window.grab_set()
        panel = ttk.Frame(window, padding=14)
        panel.pack()
        ttk.Label(panel, text=f"{row.method} · {row.ir} · {row.style}").pack(anchor="w")
        row_buttons = self.row(panel, pady=(8, 0))
        audio = {"Dry pickup": take.audio[:, 0], "Processed": processed, "Mic reference": take.audio[:, 1]}
        gain = min(1, .8 / max(1e-12, *(np.max(np.abs(s)) for s in audio.values())))

        def play(samples):
            try:
                sd.play(samples * gain, take.rate)
            except sd.PortAudioError as error:
                messagebox.showerror("Playback unavailable", str(error), parent=window)

        def save_render():
            path = self.dialogs.save_wav(parent=window, filetypes=WAV, defaultextension=".wav",
                                         initialfile=f"{row.ir}_{row.style.replace(' ', '_')}_processed.wav")
            if path:
                try:
                    wavfile.write(path, take.rate, processed.astype(np.float32, copy=False))
                except OSError as error:
                    messagebox.showerror("Could not export audio", str(error), parent=window)

        for label, samples in audio.items():
            ttk.Button(row_buttons, text=label, command=lambda s=samples: play(s)).pack(side="left", padx=(0, 5))
        ttk.Button(row_buttons, text="Stop", command=sd.stop).pack(side="left", padx=(0, 5))
        ttk.Button(row_buttons, text="Export Processed WAV…", command=save_render).pack(side="left")

        def close():
            sd.stop()
            window.destroy()

        window.protocol("WM_DELETE_WINDOW", close)

    def close(self):
        if self.busy:
            self.closing = True
            self.cancel.set()
            self.stop.set()
        else:
            self.root.destroy()
