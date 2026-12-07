"""Score a filtered UAV IMU file against the generator's ground truth."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.signal import butter, correlate, sosfiltfilt, welch

from src.imu_data import AXES, read_filtered, read_input, read_truth, save_json


def _axis_values(values):
    return dict(zip(AXES, values.tolist()))


def error_metrics(measured, filtered, truth):
    raw_power = np.mean((measured - truth) ** 2, axis=0)
    filtered_power = np.mean((filtered - truth) ** 2, axis=0)
    floor = np.finfo(np.float64).tiny
    improvement = 10 * (np.log10(np.maximum(raw_power, floor)) - np.log10(np.maximum(filtered_power, floor)))
    return {
        "samples": len(truth),
        "raw_rmse": _axis_values(np.sqrt(raw_power)),
        "filtered_rmse": _axis_values(np.sqrt(filtered_power)),
        "delta_snr_db": _axis_values(improvement),
        "mean_delta_snr_db": float(improvement.mean()),
        "gyro_mean_delta_snr_db": float(improvement[:3].mean()),
        "acc_mean_delta_snr_db": float(improvement[3:].mean()),
    }


def motion_lag_ms(reference, estimate, fs, radius):
    """Use equal-length windows to estimate signed lag within ±radius samples."""
    centered_reference = reference[radius:-radius].copy()
    centered_reference -= centered_reference.mean()
    centered_estimate = estimate - estimate.mean()
    width = len(centered_reference)
    sums = np.r_[0.0, np.cumsum(centered_estimate)]
    squares = np.r_[0.0, np.cumsum(centered_estimate**2)]
    window_sum = sums[width:] - sums[:-width]
    window_power = squares[width:] - squares[:-width] - window_sum**2 / width
    power = np.dot(centered_reference, centered_reference) * window_power
    numerator = correlate(centered_estimate, centered_reference, mode="valid")
    valid = power > 0
    if not valid.any():
        return None
    correlation = np.full(len(numerator), -np.inf)
    correlation[valid] = numerator[valid] / np.sqrt(power[valid])
    lag = np.argmax(correlation) - radius
    return float(lag * 1000 / fs)


class ImuEvaluator:
    """Reuse reference quantities when scoring several filters on one flight."""

    def __init__(self, measured, truth):
        self.measured = measured
        self.truth = truth
        self.motion = np.array([name.split(":")[-1] != "hover" for name in truth.seg_names])[truth.seg_id]
        self.lag_radius = max(1, round(0.05 * measured.fs))
        self.lag_sos = butter(2, min(30.0, measured.fs / 4), fs=measured.fs, output="sos")
        self.active_axes = []
        if self.motion.any() and len(measured.t) > 2 * self.lag_radius + 16:
            self.lag_reference = sosfiltfilt(self.lag_sos, truth.samples, axis=0)
            noise = measured.meta["common"]["sensor_noise"]
            minimum_std = np.repeat([noise["gyro_density"], noise["acc_density"]], 3) * np.sqrt(measured.fs / 2)
            boundaries = np.r_[0, np.flatnonzero(np.diff(truth.seg_id)) + 1, len(measured.t)]
            for start, end in zip(boundaries[:-1], boundaries[1:]):
                if self.motion[start] and end - start > 2 * self.lag_radius + 16:
                    rows = slice(start, end)
                    active = self.lag_reference[rows].std(axis=0) > minimum_std
                    name = str(truth.seg_names[truth.seg_id[start]])
                    self.active_axes.append((name, rows, np.flatnonzero(active)))

    def score(self, filtered):
        measured, truth = self.measured, self.truth.samples
        if filtered.shape != truth.shape or not np.isfinite(filtered).all():
            raise ValueError("Filtered data must contain six finite channels per timestamp")
        first_second = measured.t < 1.0
        motion = self.motion
        lag = []
        if self.active_axes:
            estimate = sosfiltfilt(self.lag_sos, filtered, axis=0)
            for segment, rows, active in self.active_axes:
                for axis in active:
                    delay = motion_lag_ms(
                        self.lag_reference[rows, axis], estimate[rows, axis], measured.fs, self.lag_radius
                    )
                    if delay is not None:
                        lag.append({"segment": segment, "axis": AXES[axis], "lag_ms": delay})
        return {
            "all": error_metrics(measured.samples, filtered, truth),
            "first_second": error_metrics(measured.samples[first_second], filtered[first_second], truth[first_second]),
            "motion": error_metrics(measured.samples[motion], filtered[motion], truth[motion]) if motion.any() else None,
            "lag": lag,
        }

    def hover_diagnostics(self, filtered):
        """Use settled samples from a dedicated hover case."""
        measured, truth = self.measured, self.truth.samples
        rows = measured.t >= 1.0
        if self.motion.any() or rows.sum() < 4:
            raise ValueError("Hover diagnostics require at least one second and four samples of hover")
        nperseg = min(round(measured.fs), int(rows.sum()))
        frequency, raw_psd = welch(measured.samples[rows], measured.fs, axis=0, nperseg=nperseg)
        _, filtered_psd = welch(filtered[rows], measured.fs, axis=0, nperseg=nperseg)
        rotor_hz = float(measured.meta["common"]["drone"]["hover_rotor_hz"])
        floor = np.finfo(np.float64).tiny
        attenuation = {}
        for harmonic in (1, 2, 3):
            bins = np.abs(frequency - harmonic * rotor_hz) <= max(2.0, frequency[1])
            raw_power = raw_psd[bins].sum(axis=0)
            filtered_power = filtered_psd[bins].sum(axis=0)
            delta_db = 10 * (np.log10(np.maximum(raw_power, floor)) - np.log10(np.maximum(filtered_power, floor)))
            attenuation[f"{harmonic * rotor_hz:g}"] = _axis_values(delta_db)
        return {
            "attenuation_db_by_hz": attenuation,
            "acc_z_mean_error_m_s2": float(np.mean(filtered[rows, 5] - truth[rows, 5])),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--truth", required=True, type=Path)
    parser.add_argument("--filtered", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        measured = read_input(args.input)
        truth = read_truth(args.truth, measured)
        filtered = read_filtered(args.filtered, measured.t)
        evaluator = ImuEvaluator(measured, truth)
        result = evaluator.score(filtered)
        if not evaluator.motion.any() and np.count_nonzero(measured.t >= 1.0) >= 4:
            result["hover"] = evaluator.hover_diagnostics(filtered)
        if args.output:
            save_json(args.output, result)
        else:
            print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(2, f"{parser.prog}: {error}\n")


if __name__ == "__main__":
    main()
