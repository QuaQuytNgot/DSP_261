"""Generate shared gyro figures for each input and its saved submission."""

import argparse
from pathlib import Path

import numpy as np
from matplotlib.figure import Figure
from scipy.signal import welch

from src.evaluator.metrics import GYRO_DELAY_LIMIT_MS, baseline_b1, score_sensors
from src.evaluator.submission import find_inputs, output_filename
from src.imu_data import read_input, read_scoring_truth, read_shared_output


def plot_case(path, submission, out):
    data = read_input(path)
    name = output_filename(path, data.meta)
    truth = read_scoring_truth(path.with_name(name.stem + "_truth.npz"), data)
    filtered, meta = read_shared_output(submission / name, data.t)
    fs = data.fs
    fig = Figure(figsize=(11, 6), layout="constrained")
    grid = fig.add_gridspec(2, 2, width_ratios=(2, 1))
    time = fig.add_subplot(grid[0, 0])
    spectrum = fig.add_subplot(grid[1, 0])
    trade = fig.add_subplot(grid[:, 1])
    fig.suptitle(f"{name.stem} · {meta['method_name']} · {meta.get('rpm_mode', 'nominal')}")

    # Center a one-second window around the strongest gyro-x movement.
    width = round(fs)
    start = np.clip(np.argmax(abs(truth[:, 0])) - width // 2, 0, len(data.t) - width)
    window = slice(start, start + width)
    for label, values, color in (
        ("Measured", data.samples, "#9aa6b3"),
        ("Filtered", filtered, "#007b80"),
        ("True", truth, "#c44b15"),
    ):
        gyro = np.rad2deg(values[:, :3])
        time.plot(data.t[window], gyro[window, 0], color=color, lw=1, label=label)
        freq, psd = welch(gyro, fs, nperseg=width, axis=0)
        spectrum.semilogy(freq, psd.mean(axis=1), color=color, lw=1)
    time.set(xlabel="Time (s)", ylabel="Gyro x (°/s)")
    time.legend(ncol=3, fontsize=8)
    spectrum.axvspan(0, 80, color="#007b80", alpha=.15, label="M1")
    spectrum.axvspan(100, min(1000, .45 * fs), color="#c44b15", alpha=.1, label="M3")
    spectrum.set(xlabel="Frequency (Hz)", ylabel="Mean gyro PSD ((°/s)²/Hz)", xlim=(0, fs / 2))
    spectrum.legend()

    for label, values in (("B0", data.samples), ("B1", baseline_b1(data.samples, fs)),
                          (meta["method_name"], filtered)):
        score = score_sensors(data.samples, values, truth, fs)["gyro"]
        quiet = score.m2_ms is None
        trade.scatter(score.m3_db, 0 if quiet else score.m2_ms, label=label, zorder=3)
    trade.set(xlabel="M3 (dB)", ylabel="M2 (ms)" if not quiet else "M2 unavailable")
    trade.axvline(score.b1_m3_db, color="gray", ls="--")
    left = trade.get_xlim()[0]
    if quiet:
        trade.set_yticks([])
        trade.axvspan(left, score.b1_m3_db, color="green", alpha=.12)
    else:
        trade.fill_between([left, score.b1_m3_db], 0, GYRO_DELAY_LIMIT_MS, color="green", alpha=.12)
    trade.legend(loc="upper center", bbox_to_anchor=(.5, 1.12), ncol=3, fontsize=8)
    destination = out / name.with_suffix(".png")
    destination.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destination, dpi=140)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("--data", "--submission", "--out"):
        parser.add_argument(flag, type=Path, required=True)
    args = parser.parse_args()
    for path in find_inputs(args.data):
        plot_case(path, args.submission, args.out)
