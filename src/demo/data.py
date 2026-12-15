"""Build demo views from the project's datasets and filter profile configuration."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.signal import welch

from src.algorithm.filter import FilterSpec, filter_dataset
from src.evaluator.evaluate import error_metrics
from src.imu_data import AXES, PROJECT_CONFIG, load_config, read_filtered, read_input, read_truth


DEMO_CONFIG = PROJECT_CONFIG.with_name("demo.yaml")
MAX_TRACE_POINTS = 3600


@dataclass(frozen=True)
class Profile:
    label: str
    spec: FilterSpec | None = None
    output_dir: Path | None = None


@lru_cache(maxsize=8)
def _input(path, modified):
    return read_input(path)


@lru_cache(maxsize=8)
def _truth(path, modified, input_path, input_modified):
    return read_truth(path, _input(input_path, input_modified))


@lru_cache(maxsize=12)
def _run_filter(input_path, modified, spec):
    return filter_dataset(_input(input_path, modified), spec)


@lru_cache(maxsize=12)
def _saved_filter(path, modified, input_path, input_modified):
    return read_filtered(path, _input(input_path, input_modified).t)


def _plot_points(t, y):
    if len(t) <= MAX_TRACE_POINTS:
        return {"x": t.tolist(), "y": y.tolist()}
    # Keep extrema from each interval so spikes survive reducing a long trace.
    edges = np.linspace(0, len(t), MAX_TRACE_POINTS // 2, dtype=int)
    indices = [0, len(t) - 1]
    for start, end in zip(edges[:-1], edges[1:]):
        values = y[start:end]
        indices.extend((start + int(values.argmin()), start + int(values.argmax())))
    rows = np.unique(indices)
    return {"x": t[rows].tolist(), "y": y[rows].tolist()}


def _spectrum(y, fs):
    if len(y) < 2:
        return {"x": [], "y": []}
    frequency, power = welch(y, fs=fs, nperseg=min(len(y), max(2, round(fs)), 4096))
    return {"x": frequency.tolist(), "y": (10 * np.log10(np.maximum(power, 1e-20))).tolist()}


def _segments(t, truth):
    if truth is None:
        return []
    boundaries = np.r_[0, np.flatnonzero(np.diff(truth.seg_id)) + 1, len(t)]
    return [
        {
            "name": str(truth.seg_names[truth.seg_id[start]]).split(":", 1)[-1],
            "start": float(t[start]),
            "end": float(t[end - 1]),
        }
        for start, end in zip(boundaries[:-1], boundaries[1:])
    ]


def _time_window(t, start, end, segments):
    duration = float(t[-1])
    if start is None and end is None:
        motion_start = next((segment["start"] for segment in segments if segment["name"] != "hover"), 0.0)
        start = max(0.0, motion_start - 0.2)
        end = min(duration, start + 3.0)
    else:
        start = 0.0 if start is None else start
        end = duration if end is None else end
    if not (0 <= start <= end <= duration):
        raise ValueError(f"Khoảng xem phải nằm trong bản ghi từ 0 đến {duration:g} giây")
    rows = slice(np.searchsorted(t, start), np.searchsorted(t, end, side="right"))
    if rows.start == rows.stop:
        raise ValueError("Khoảng xem cần chứa ít nhất một mẫu")
    return rows


class DemoData:
    def __init__(self, data_dir, config=DEMO_CONFIG, project_config=PROJECT_CONFIG):
        self.data_dir = Path(data_dir)
        self.config = Path(config)
        self.project_config = Path(project_config)

    def _cases(self):
        return {
            path.stem.removesuffix("_input"): path
            for path in sorted(self.data_dir.glob("*_input.npz"))
            if path.is_file()
        }

    def _config(self):
        config = load_config(self.config)
        if not isinstance(config, dict) or not isinstance(config.get("profiles", {}), dict):
            raise ValueError("Cấu hình demo cần một mapping profiles trong YAML")
        return config

    def _profiles(self, config):
        profiles = {}
        for key, entry in config.get("profiles", {}).items():
            if not isinstance(key, str) or not key:
                raise ValueError("Mỗi hồ sơ bộ lọc cần một khóa dạng văn bản")
            if not isinstance(entry, dict) or not isinstance(entry.get("label"), str):
                raise ValueError(f"Hồ sơ {key} cần một label dạng văn bản")
            sources = [name for name in ("project_default", "filter", "output_dir") if name in entry]
            if len(sources) != 1:
                raise ValueError(f"Hồ sơ {key} cần một nguồn bộ lọc")
            if sources[0] == "project_default" and entry["project_default"] is not True:
                raise ValueError(f"Hồ sơ {key} dùng cấu hình dự án với project_default: true")
            label = entry["label"]
            if sources[0] == "output_dir":
                profiles[key] = Profile(label, output_dir=self.config.parent / entry["output_dir"])
            else:
                parameters = (
                    load_config(self.project_config)["filter"]
                    if sources[0] == "project_default" else entry["filter"]
                )
                profiles[key] = Profile(label, spec=FilterSpec(**parameters))
        return profiles

    def catalog(self):
        config = self._config()
        cases = self._cases()
        return {
            "cases": list(cases),
            "default_case": config.get("default_case"),
            "default_profile": config.get("default_profile"),
            "comparison_profile": config.get("comparison_profile"),
            "profiles": [
                {
                    "id": key,
                    "label": profile.label,
                    "cases": (
                        [case for case in cases if (profile.output_dir / f"{case}_filtered.npz").is_file()]
                        if profile.output_dir is not None else None
                    ),
                }
                for key, profile in self._profiles(config).items()
            ],
        }

    def view(self, case, axis, primary="", comparison="", start=None, end=None, spectrum="residual"):
        cases = self._cases()
        if case not in cases:
            raise ValueError("Bản ghi đã chọn không có trong thư mục dữ liệu")
        if axis not in AXES:
            raise ValueError("Trục IMU không hợp lệ")
        if spectrum not in ("signal", "residual"):
            raise ValueError("Chế độ phổ không hợp lệ")
        axis_index = AXES.index(axis)
        input_path = cases[case]
        input_modified = input_path.stat().st_mtime_ns
        measured = _input(input_path, input_modified)
        truth_path = input_path.with_name(f"{case}_truth.npz")
        truth = (
            _truth(truth_path, truth_path.stat().st_mtime_ns, input_path, input_modified)
            if truth_path.is_file() else None
        )
        segments = _segments(measured.t, truth)
        rows = _time_window(measured.t, start, end, segments)
        time = measured.t[rows]
        raw = measured.samples[rows]
        reference = truth.samples[rows] if truth is not None else None
        if reference is None:
            spectrum = "signal"

        profiles = self._profiles(self._config())
        signals = [("raw", "Đo gốc", raw)]
        if reference is not None:
            signals.append(("truth", "Ground truth", reference))
        for role, key in (("primary", primary), ("comparison", comparison)):
            if not key or (role == "comparison" and key == primary):
                continue
            if key not in profiles:
                raise ValueError(f"Bộ lọc {key} không có trong cấu hình")
            profile = profiles[key]
            if profile.output_dir is not None:
                path = profile.output_dir / f"{case}_filtered.npz"
                if not path.is_file():
                    raise ValueError(f"{profile.label} chưa có kết quả cho {case}")
                filtered = _saved_filter(path, path.stat().st_mtime_ns, input_path, input_modified)
            else:
                filtered = _run_filter(input_path, input_modified, profile.spec)
            signals.append((role, profile.label, filtered[rows]))

        traces = []
        scores = []
        for role, label, values in signals:
            signal = values[:, axis_index]
            frequency = None
            if spectrum == "signal":
                frequency = _spectrum(signal, measured.fs)
            elif role != "truth":
                frequency = _spectrum(signal - reference[:, axis_index], measured.fs)
            traces.append({"role": role, "label": label, "time": _plot_points(time, signal), "frequency": frequency})
            if reference is not None and role != "truth":
                score = error_metrics(raw, values, reference)
                scores.append({
                    "role": role,
                    "label": label,
                    "rmse": score["filtered_rmse"][axis],
                    "delta_snr_db": score["delta_snr_db"][axis],
                })

        rotor_hz = measured.motor_speed[rows] / (2 * np.pi)
        harmonics = measured.meta.get("common", {}).get("vibration", {}).get("harmonics", [])
        bands = []
        for order in range(1, len(harmonics) + 1):
            low = float(order * rotor_hz.min())
            high = min(float(order * rotor_hz.max()), measured.fs / 2)
            if low < high or 0 < low == high < measured.fs / 2:
                bands.append({"order": order, "low": low, "high": high})
        return {
            "case": case,
            "axis": axis,
            "unit": "rad/s" if axis.startswith("gyro") else "m/s²",
            "fs": measured.fs,
            "duration": float(measured.t[-1]),
            "version": measured.meta.get("version"),
            "truth": reference is not None,
            "spectrum": spectrum,
            "window": {"start": float(time[0]), "end": float(time[-1]), "samples": len(time)},
            "segments": segments,
            "traces": traces,
            "bands": bands,
            "scores": scores,
        }
