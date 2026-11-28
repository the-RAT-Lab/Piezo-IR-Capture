"""Spectral diagnostics for natural excitation captures."""

from tkinter import StringVar, Toplevel, ttk

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure


def show_diagnostics(root, measurement):
    window = Toplevel(root)
    window.title("Piezo IR · Spectral Diagnostics")
    window.geometry("850x600")
    panel = ttk.Frame(window, padding=10)
    panel.pack(fill="both", expand=True)
    controls = ttk.Frame(panel)
    controls.pack(fill="x")
    style = StringVar(value="Universal")
    view = StringVar(value="Spectral coverage")
    detail = StringVar()
    styles = ttk.Combobox(controls, textvariable=style, state="readonly", values=tuple(measurement.transfers), width=15)
    views = ttk.Combobox(controls, textvariable=view, state="readonly", width=24, values=(
        "Spectral coverage", "Transfer magnitude", "Transfer phase", "Coherence", "SNR", "Regularization", "Reliability",
    ))
    styles.pack(side="left", padx=(0, 8))
    views.pack(side="left")
    ttk.Label(panel, textvariable=detail, wraplength=780).pack(side="bottom", fill="x")
    figure = Figure(layout="constrained", figsize=(8, 4))
    canvas = FigureCanvasTkAgg(figure, master=panel)
    canvas.get_tk_widget().pack(fill="both", expand=True, pady=6)

    def db(power):
        return 10 * np.log10(np.maximum(power, 1e-24))

    def redraw(_event=None):
        figure.clear()
        axis = figure.add_subplot()
        transfer = measurement.transfers[style.get()]
        frequency = measurement.frequency[1:]

        def trace(samples, label, **kwargs):
            axis.semilogx(frequency, samples[1:], label=label, **kwargs)

        name = view.get()
        if name == "Spectral coverage":
            trace(db(transfer.spectra.pickup), "Pickup PSD")
            trace(db(transfer.spectra.mic), "Mic PSD")
            trace(db(np.abs(transfer.spectra.cross)), "Cross-power magnitude")
            axis.set_ylabel("dB relative to full scale²/Hz")
        elif name == "Transfer magnitude":
            trace(db(np.abs(transfer.original) ** 2), "Unregularized", alpha=.45)
            trace(db(np.abs(transfer.response) ** 2), "Selected estimator")
            trace(db(np.abs(np.fft.rfft(transfer.ir, n=measurement.settings.size)) ** 2), "Exported FIR")
            axis.set_ylabel("Gain (dB)")
        elif name == "Transfer phase":
            trace(np.angle(transfer.response, deg=True), "Estimate", alpha=.55)
            trace(np.angle(np.fft.rfft(transfer.ir, n=measurement.settings.size), deg=True), "Exported FIR")
            axis.set_ylabel("Wrapped phase (degrees)")
        elif name == "Coherence":
            trace(transfer.coherence, "Magnitude-squared coherence")
            axis.axhline(.5, color="gray", linestyle="--", linewidth=1)
            axis.set_ylim(-.02, 1.02)
        elif name == "SNR":
            if transfer.snr_db is None:
                axis.text(.5, .5, "Record or import a noise-floor take to estimate SNR.",
                          ha="center", va="center", transform=axis.transAxes)
            else:
                trace(transfer.snr_db[0], "Pickup")
                trace(transfer.snr_db[1], "Mic")
            axis.set_ylabel("Estimated SNR (dB)")
        elif name == "Regularization":
            trace(db(transfer.spectra.pickup), "Pickup PSD")
            trace(db(transfer.regularization), "Regularizer")
            axis.set_ylabel("dB relative to full scale²/Hz")
        else:
            trace(transfer.unreliable.astype(float), "Flagged for review", drawstyle="steps-mid")
            axis.set_yticks((0, 1), ("No flag", "Review"))
            axis.set_ylim(-.1, 1.1)
            axis.set_ylabel("Weak excitation, regularization, gain cap or low coherence")
        for mask, color, label in (
            (transfer.low_excitation, "#f0bd51", "Low pickup energy"),
            (transfer.substantial_regularization, "#d96c4e", "Strong regularization"),
        ):
            axis.fill_between(frequency, 0, 1, where=mask[1:], transform=axis.get_xaxis_transform(),
                              color=color, alpha=.18, label=label)
        axis.set_xscale("log")
        axis.set_xlim(max(20, frequency[0]), frequency[-1])
        axis.set_xlabel("Frequency (Hz)")
        axis.grid(alpha=.2, which="both")
        axis.legend(fontsize=8, loc="best")
        detail.set(f"{transfer.spectra.frames:,} windows · {100 * transfer.discarded_energy:.1f}% IR energy removed "
                   f"by causal extraction and taper · low coherence alone does not establish low excitation.")
        canvas.draw_idle()

    styles.bind("<<ComboboxSelected>>", redraw)
    views.bind("<<ComboboxSelected>>", redraw)
    redraw()
