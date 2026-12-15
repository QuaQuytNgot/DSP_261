"""M0–M3 for the shared IMU evaluation protocol."""

from dataclasses import dataclass

import numpy as np
from scipy.integrate import trapezoid
from scipy.signal import butter, sosfilt, sosfilt_zi, sosfiltfilt, welch


GYRO_DELAY_LIMIT_MS = 3.0
GATE_TOLERANCE = 1e-9


@dataclass(frozen=True)
class SensorMetrics:
    bias: np.ndarray
    m1: float
    m2_ms: float | None
    m3_db: float
    b1_m3_db: float


def baseline_b1(samples, fs):
    """Filter gyro at 100 Hz and accelerometer at 50 Hz, causally."""
    result = np.empty(samples.shape, dtype=np.float64)
    for channels, cutoff in ((slice(0, 3), 100.0), (slice(3, 6), 50.0)):
        values = samples[:, channels]
        sos = butter(2, cutoff, fs=fs, output="sos")
        initial = sosfilt_zi(sos)[:, :, None] * values[0]
        result[:, channels], _ = sosfilt(sos, values, axis=0, zi=initial)
    return result


def _estimate_delay_ms(filtered, truth, fs):
    limit = int(np.floor(0.020 * fs))
    if len(truth) <= limit + 1:
        raise ValueError("M2 needs at least two samples after the trim and 20 ms search range")
    end = len(truth)
    rms = np.array([
        np.sqrt(np.mean((filtered[lag:] - truth[:end - lag]) ** 2))
        for lag in range(limit + 1)
    ])
    best = int(rms.argmin())
    refinement = 0.0
    if 0 < best < limit:
        left, middle, right = rms[best - 1:best + 2]
        curvature = left + right - 2 * middle
        if abs(curvature) > 1e-15:
            refinement = float(np.clip((left - right) / (2 * curvature), -1, 1))
    return 1000 * (best + refinement) / fs


def _band_power(samples, fs):
    upper = min(1000.0, 0.9 * fs / 2)
    if upper <= 100:
        raise ValueError(f"Sampling rate {fs:g} Hz has no M3 band above 100 Hz")
    nperseg = min(len(samples), max(8, round(fs)))
    frequency, psd = welch(samples, fs=fs, nperseg=nperseg, axis=0, detrend="constant")
    band = (frequency >= 100) & (frequency <= upper)
    if np.count_nonzero(band) < 2:
        raise ValueError("M3 needs at least two Welch bins in the vibration band")
    return trapezoid(psd[band], frequency[band], axis=0)


def score_sensors(measured, filtered, truth, fs, *, skip_quiet_delay=False):
    """Return gyro (degrees/s) and accelerometer (m/s²) metric records."""
    if not np.isfinite(fs) or fs <= 160:
        raise ValueError("The sampling rate must place LP80 below Nyquist")
    if measured.ndim != 2 or measured.shape[1] != 6 or not (
        measured.shape == filtered.shape == truth.shape
    ):
        raise ValueError("Measured, filtered and truth arrays must share shape (N, 6)")
    if not all(np.isfinite(values).all() for values in (measured, filtered, truth)):
        raise ValueError("Scoring arrays must contain finite values")
    trim = round(0.5 * fs)
    keep = slice(trim, len(measured) - trim)
    if len(measured) - 2 * trim < 2:
        raise ValueError("M0–M2 need a record longer than the one-second edge trim")

    lp80 = butter(4, 80.0, fs=fs, output="sos")
    b1 = baseline_b1(measured, fs)
    powers = [_band_power(values, fs) for values in (measured, filtered, b1)]
    error = filtered - truth
    bias = error[keep].mean(axis=0)
    motion_error = sosfiltfilt(lp80, error, axis=0)[keep]
    motion_error -= motion_error.mean(axis=0)
    smooth_output = sosfiltfilt(lp80, filtered, axis=0)[keep]
    smooth_truth = sosfiltfilt(lp80, truth, axis=0)[keep]

    scores = {}
    for sensor, columns, scale, motion_min in (
        ("gyro", slice(0, 3), 180 / np.pi, 0.5),
        ("acc", slice(3, 6), 1.0, 0.02),
    ):
        raw_power, filtered_power, baseline_power = (float(power[columns].sum()) for power in powers)
        if raw_power <= 0:
            raise ValueError(f"{sensor} reference has zero measured M3 band power")
        floor = np.finfo(float).tiny
        reference = smooth_truth[:, columns]
        reference_motion = reference - reference.mean(axis=0)
        reference_rms = np.sqrt(np.mean(reference_motion**2)) * scale
        delay = (
            None if skip_quiet_delay and reference_rms < motion_min
            else _estimate_delay_ms(smooth_output[:, columns], reference, fs)
        )
        scores[sensor] = SensorMetrics(
            bias=bias[columns] * scale,
            m1=float(np.sqrt(np.mean(motion_error[:, columns] ** 2)) * scale),
            m2_ms=delay,
            m3_db=float(10 * np.log10(max(filtered_power / raw_power, floor))),
            b1_m3_db=float(10 * np.log10(max(baseline_power / raw_power, floor))),
        )
    return scores


def gyro_eligible(score):
    delay_ok = score.m2_ms is None or score.m2_ms <= GYRO_DELAY_LIMIT_MS + GATE_TOLERANCE
    return delay_ok and score.m3_db <= score.b1_m3_db + GATE_TOLERANCE
