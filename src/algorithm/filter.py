"""Causal UAV IMU filtering for UAV-IMU-COMMON datasets."""

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfilt, sosfilt_zi

from src.algorithm.predictive import MotionBlend, SELECTED
from src.imu_data import PROJECT_CONFIG, load_config, read_input, save_filtered


METHODS = ("raw", "lowpass", "notch", "rls", "motion_fir")


@dataclass(frozen=True)
class FilterSpec:
    method: str
    cutoff_hz: float | None = None
    bandwidth_hz: float = 8.0
    ridge: float = 1.0


class _CausalSOS:
    def __init__(self, fs, cutoff, btype):
        self.sos = butter(2, cutoff, btype=btype, fs=fs, output="sos")
        self.steady_state = sosfilt_zi(self.sos)[:, :, None]
        self.state = None

    def process(self, values):
        if self.state is None:
            self.state = self.steady_state * values[0]
        result, self.state = sosfilt(self.sos, values, axis=0, zi=self.state)
        return result


class _DynamicNotch:
    def __init__(self, fs, bandwidth):
        if not np.isfinite(bandwidth) or not 0 < bandwidth < fs / 2:
            raise ValueError("Notch bandwidth must be between zero and Nyquist")
        self.orders_over_fs = np.arange(1, 4) / fs
        self.gain = 1 / (1 + np.tan(np.pi * bandwidth / fs))
        self.a2 = 2 * self.gain - 1
        self.state = None

    def process(self, values, motor_speed):
        angles = motor_speed[:, :, None] * self.orders_over_fs
        if np.any(angles >= np.pi):
            raise ValueError("A motor harmonic is at or above Nyquist")
        a1 = (-2 * self.gain * np.cos(angles)).reshape(len(values), -1)
        if self.state is None:
            self.state = np.broadcast_to(values[0], (4, a1.shape[1], 6)).copy()
        x1, x2, y1, y2 = self.state
        result = np.empty_like(values)
        for index, sample in enumerate(values):
            for section, coefficient in enumerate(a1[index]):
                section_output = (
                    self.gain * (sample + x2[section])
                    + coefficient * (x1[section] - y1[section])
                    - self.a2 * y2[section]
                )
                x2[section], x1[section] = x1[section], sample
                y2[section], y1[section] = y1[section], section_output
                sample = section_output
            result[index] = sample
        return result


class _HarmonicRLS:
    def __init__(self, fs, common, ridge):
        if not np.isfinite(ridge) or ridge <= 0:
            raise ValueError("RLS ridge must be positive")
        # COMMON 1.0 defaults for team inputs that provide only meta.fs.
        common = common or {}
        harmonics = np.asarray(common.get("vibration", {}).get("harmonics", [1.0, 0.5, 0.25]), dtype=float)
        hover_hz = float(common.get("drone", {}).get("hover_rotor_hz", 150.0))
        if (
            harmonics.ndim != 1
            or not harmonics.size
            or not np.isfinite(harmonics).all()
            or not np.isfinite(hover_hz)
            or hover_hz <= 0
        ):
            raise ValueError("Invalid baseline harmonic weights or hover rotor speed")
        self.fs = fs
        self.harmonics = harmonics
        self.hover_rad_s = 2 * np.pi * hover_hz
        self.orders = np.arange(1, len(harmonics) + 1)
        self.speed_sum = np.zeros(4)
        feature_count = 4 * len(harmonics) * 2
        self.weights = np.zeros((feature_count, 6))
        self.covariance = np.eye(feature_count) / ridge
        self.highpass = _CausalSOS(fs, 40.0, "highpass")

    def process(self, values, motor_speed):
        # Match the generator's cumulative phase across block boundaries.
        speed_integral = np.vstack((self.speed_sum, motor_speed))
        np.cumsum(speed_integral, axis=0, out=speed_integral)
        self.speed_sum = speed_integral[-1].copy()
        phase = (speed_integral[1:, :, None] / self.fs) * self.orders
        amplitude = ((motor_speed / self.hover_rad_s) ** 2)[:, :, None] * self.harmonics
        carriers = np.stack((amplitude * np.sin(phase), amplitude * np.cos(phase)), axis=-1)
        carriers = carriers.reshape(len(values), -1)
        fit = self.highpass.process(np.column_stack((values, carriers)))
        result = np.empty_like(values)
        weights, covariance = self.weights, self.covariance
        for index, sample in enumerate(values):
            # Predict with the weights from the preceding sample.
            result[index] = sample - carriers[index] @ weights
            reference = fit[index, 6:]
            error = fit[index, :6] - reference @ weights
            projected = covariance @ reference
            denominator = 1 + reference @ projected
            weights += np.outer(projected / denominator, error)
            covariance -= np.outer(projected, projected) / denominator
        return result


class CausalImuFilter:
    """Process contiguous blocks of six IMU channels and four rotor speeds."""

    def __init__(self, fs, spec, common=None):
        if not np.isfinite(fs) or fs <= 0:
            raise ValueError("Sampling rate must be positive")
        if spec.method not in METHODS:
            raise ValueError(f"Unknown filter method {spec.method}")
        if spec.method == "lowpass" and spec.cutoff_hz is None:
            raise ValueError("Low-pass filtering requires a cutoff frequency")
        if spec.method == "raw" and spec.cutoff_hz is not None:
            raise ValueError("The raw method requires an empty cutoff frequency")
        self.stage = None
        if spec.method == "motion_fir":
            self.stage = MotionBlend(fs, **SELECTED)
        if spec.method == "notch":
            self.stage = _DynamicNotch(fs, spec.bandwidth_hz)
        if spec.method == "rls":
            self.stage = _HarmonicRLS(fs, common, spec.ridge)
        self.lowpass = None
        if spec.cutoff_hz is not None:
            self.lowpass = _CausalSOS(fs, spec.cutoff_hz, "lowpass")

    def process(self, values, motor_speed):
        if values.ndim != 2 or values.shape[1] != 6 or motor_speed.shape != (len(values), 4):
            raise ValueError("Expected an (N, 6) IMU block and an (N, 4) motor speed block")
        if not len(values):
            return values.copy()
        if self.stage is not None:
            values = self.stage.process(values, motor_speed)
        if self.lowpass is not None:
            values = self.lowpass.process(values)
        return values


def filter_dataset(data, spec, block_size=512):
    if block_size <= 0:
        raise ValueError("block_size must be positive")
    filter_state = CausalImuFilter(data.fs, spec, data.meta.get("common"))
    result = np.empty_like(data.samples)
    for start in range(0, len(data.t), block_size):
        rows = slice(start, start + block_size)
        result[rows] = filter_state.process(data.samples[rows], data.motor_speed[rows])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--config", type=Path, default=PROJECT_CONFIG)
    parser.add_argument("--method", choices=METHODS)
    parser.add_argument("--cutoff-hz", type=float)
    parser.add_argument("--bandwidth-hz", type=float)
    parser.add_argument("--ridge", type=float)
    parser.add_argument("--block-size", type=int, default=512)
    args = parser.parse_args()
    try:
        options = load_config(args.config)["filter"] if args.method is None else {"method": args.method}
        for key in ("cutoff_hz", "bandwidth_hz", "ridge"):
            override = getattr(args, key)
            if override is not None:
                options[key] = override
        if options["method"] == "lowpass":
            options.setdefault("cutoff_hz", 40.0)
        default_name = f"{args.input.stem.removesuffix('_input')}_filtered.npz"
        output = args.output or args.input.with_name(default_name)
        if output.resolve() == args.input.resolve():
            raise ValueError("The output and input must have different paths")
        data = read_input(args.input)
        spec = FilterSpec(**options)
        save_filtered(output, data.t, filter_dataset(data, spec, args.block_size))
        print(f"{spec.method} processed {len(data.t)} samples at {data.fs:g} Hz into {output}")
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(2, f"{parser.prog}: {error}\n")


if __name__ == "__main__":
    main()
