"""Read the common IMU dataset and write the team's filter output."""

import json
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import yaml


PROJECT_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "project.yaml"
AXES = ("gyro_x", "gyro_y", "gyro_z", "acc_x", "acc_y", "acc_z")


@dataclass(frozen=True)
class ImuInput:
    t: np.ndarray
    samples: np.ndarray
    motor_speed: np.ndarray
    fs: float
    meta: dict


@dataclass(frozen=True)
class ImuTruth:
    samples: np.ndarray
    seg_id: np.ndarray
    seg_names: np.ndarray


def load_config(path=PROJECT_CONFIG):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _real_array(data, key, shape):
    values = data[key]
    if values.shape != shape or values.dtype.kind not in "fiu":
        raise ValueError(f"{key} must be a real array with shape {shape}")
    values = values.astype(np.float64, copy=False)
    if not np.isfinite(values).all():
        raise ValueError(f"{key} contains non-finite values")
    return values


def _signals(data, suffix, count):
    return np.column_stack(
        (
            _real_array(data, f"gyro_{suffix}", (count, 3)),
            _real_array(data, f"acc_{suffix}", (count, 3)),
        )
    )


def _metadata(data):
    metadata = data["meta"]
    if metadata.shape != () or metadata.dtype.kind not in "US":
        raise ValueError("meta must be a scalar JSON string")
    meta = json.loads(metadata.item())
    if not isinstance(meta, dict):
        raise ValueError("meta must describe a JSON object")
    return meta


def read_input_metadata(path):
    with np.load(path, allow_pickle=False) as data:
        return _metadata(data)


def read_input(path):
    with np.load(path, allow_pickle=False) as data:
        meta = _metadata(data)
        fs = float(meta["fs"])
        if not np.isfinite(fs) or fs <= 0:
            raise ValueError("meta.fs must be a positive sampling rate")
        count = data["t"].size
        t = _real_array(data, "t", (count,))
        if not count or t[0] != 0 or not np.allclose(np.diff(t), 1 / fs, atol=1e-10, rtol=1e-7):
            raise ValueError("t must start at zero and have uniform spacing of 1 / meta.fs")
        samples = _signals(data, "meas", count)
        motor_speed = _real_array(data, "motor_speed", (count, 4))
        if np.any(motor_speed < 0):
            raise ValueError("motor_speed must contain nonnegative speeds in rad/s")
    return ImuInput(t, samples, motor_speed, fs, meta)


def _check_timestamps(data, t):
    if not np.array_equal(_real_array(data, "t", t.shape), t):
        raise ValueError("The timestamps must match the input file")


def read_scoring_truth(path, measured):
    """Read the truth fields used by the shared scorer."""
    with np.load(path, allow_pickle=False) as data:
        if "t" in data:
            timestamps = _real_array(data, "t", measured.t.shape)
            if not np.allclose(timestamps, measured.t, rtol=0, atol=1e-10):
                raise ValueError("The truth timestamps must match the input file")
        meta = _metadata(data) if "meta" in data else {}
        if "fs" in meta and not np.isclose(float(meta["fs"]), measured.fs, rtol=0, atol=1e-9):
            raise ValueError("The input and truth sampling rates differ")
        if "seed" in meta and "seed" in measured.meta and meta["seed"] != measured.meta["seed"]:
            raise ValueError("The input and truth seeds differ")
        return _signals(data, "true", len(measured.t))


def read_truth(path, measured):
    with np.load(path, allow_pickle=False) as data:
        t = measured.t
        _check_timestamps(data, t)
        meta = _metadata(data)
        matching_fields = ("version", "fs", "seed", "name", "trajectory", "common")
        if any(meta.get(key) != measured.meta.get(key) for key in matching_fields):
            raise ValueError("Input and truth metadata describe different generator runs")
        samples = _signals(data, "true", len(t))
        seg_names = data["seg_names"]
        seg_id = data["seg_id"]
        if seg_names.ndim != 1 or seg_names.dtype.kind != "U":
            raise ValueError("seg_names must be a one-dimensional string array")
        if seg_id.shape != t.shape or seg_id.dtype.kind not in "iu":
            raise ValueError("seg_id must contain an integer segment ID for each timestamp")
        if np.any(seg_id < 0) or np.any(seg_id >= len(seg_names)):
            raise ValueError("seg_id contains an invalid segment index")
    return ImuTruth(samples, seg_id, seg_names)


def read_filtered(path, t):
    with np.load(path, allow_pickle=False) as data:
        _check_timestamps(data, t)
        return _signals(data, "filtered", len(t))


def read_shared_output(path, t):
    with np.load(path, allow_pickle=False) as data:
        if "t" in data.files:
            _check_timestamps(data, t)
        return _signals(data, "filt", len(t)), _metadata(data)


def save_shared_output(path, samples, metadata):
    if samples.ndim != 2 or samples.shape[1] != len(AXES) or not np.isfinite(samples).all():
        raise ValueError("Expected six finite filtered channels")
    with atomic_output(path) as stream:
        np.savez_compressed(
            stream,
            gyro_filt=samples[:, :3],
            acc_filt=samples[:, 3:],
            meta=json.dumps(metadata, ensure_ascii=False, allow_nan=False),
        )


@contextmanager
def atomic_output(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary_path = Path(stream.name)
            yield stream
        temporary_path.replace(path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def save_filtered(path, t, samples):
    if samples.shape != (len(t), len(AXES)) or not np.isfinite(samples).all():
        raise ValueError("Expected six finite filtered values per timestamp")
    with atomic_output(path) as stream:
        np.savez_compressed(
            stream,
            t=t,
            gyro_filtered=samples[:, :3],
            acc_filtered=samples[:, 3:],
        )


def save_json(path, result):
    payload = json.dumps(result, indent=2, allow_nan=False) + "\n"
    with atomic_output(path) as stream:
        stream.write(payload.encode("utf-8"))
