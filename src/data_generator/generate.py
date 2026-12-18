"""Add a reproducible, transient frame resonance to four COMMON recordings."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from scipy.signal import butter, sosfilt

from src.imu_data import read_input, read_truth


# Stable stream identifiers keep recordings independent of generation order.
CASES = {"hover": ("tune", 1), "line": ("tune", 2),
         "circle": ("test", 3), "demo": ("test", 4)}
BAND_HZ = (110, 130)
RMS_RATIO = 0.06
RING_RATIO = 0.018
RING_HZ = (68, 86)
DECAY_S = (0.07, 0.14)


def rms(values):
    return float(np.sqrt(np.mean(values ** 2)))


def frame_vibration(data, vibration, rng):
    """Scale a colored excitation to a fixed fraction of pooled sensor RMS."""
    t = data.t
    if data.fs <= 2 * BAND_HZ[1] or t[-1] < 4:
        raise ValueError("Frame resonance requires fs > 260 Hz and duration >= 4 s")
    hover = 2 * np.pi * data.meta["common"]["drone"]["hover_rotor_hz"]
    load = np.mean((data.motor_speed / hover) ** 2, axis=1)
    # Preserve calibration, fade in for 0.5 s and double excitation mid-flight.
    fade = np.sin(0.5 * np.pi * np.clip((t - 1) / 0.5, 0, 1)) ** 2
    pulse = np.sin(np.pi * np.clip((t / t[-1] - 0.4) / 0.2, 0, 1)) ** 2
    sos = butter(3, BAND_HZ, btype="bandpass", fs=data.fs, output="sos")
    colored = sosfilt(sos, rng.standard_normal(vibration.shape), axis=0)
    extra = colored * (load * fade * (1 + pulse))[:, None]
    if not np.isfinite(extra).all() or rms(extra) == 0:
        raise ValueError("Invalid excitation or no active motors after calibration")
    return extra * (RMS_RATIO * rms(vibration) / rms(extra))


def ringdown(t, rng):
    """One excitation schedule for both sensors, with six signed axis gains."""
    waves = np.zeros((len(t), 6))
    # One onset per 1.5 s interval, with jitter and room for the decay.
    for start in np.arange(1, t[-1] - 1, 1.5):
        onset = start + rng.uniform(0.05, 0.4)
        frequency = rng.uniform(*RING_HZ)
        tau = rng.uniform(*DECAY_S)
        gains = rng.normal(size=(2, 3))
        gains /= np.linalg.norm(gains, axis=1, keepdims=True)
        lo, hi = np.searchsorted(t, [onset, onset + 7 * tau])
        elapsed = t[lo:hi] - onset
        pulse = np.exp(-elapsed / tau) * np.sin(2 * np.pi * frequency * elapsed)
        waves[lo:hi] += pulse[:, None] * gains.ravel()
    return waves


def generate_case(source, out, name, seed, profile="ringdown"):
    group, stream = CASES[name]
    input_path = source / f"{name}_input.npz"
    truth_path = source / f"{name}_truth.npz"
    data = read_input(input_path)
    read_truth(truth_path, data)
    if data.meta["name"] != name or data.meta.get("case") or data.meta.get("group"):
        raise ValueError(f"Expected original COMMON recording for {name}")
    with np.load(input_path, allow_pickle=False) as inputs, np.load(truth_path, allow_pickle=False) as reference:
        measured, truth = dict(inputs), dict(reference)
    meta = data.meta
    meta.update(case=f"{profile}_{group}", group=group)
    meta["frame_resonance"] = {
        "version": 1, "seed": seed, "stream": stream, "band_hz": BAND_HZ,
        "rms_ratio": RMS_RATIO, "pulse_fraction": [0.4, 0.6], "peak_gain": 2,
    }
    rng = np.random.default_rng([seed, stream])
    if profile == "ringdown":
        # Independent stream preserves the exact excitation of the frame profile.
        pulses = ringdown(data.t, np.random.default_rng([seed, stream, 1]))
        meta["ringdown"] = {
            "version": 1, "frequency_hz": RING_HZ, "decay_s": DECAY_S,
            "interval_s": 1.5, "jitter_s": [0.05, 0.4], "rms_ratio": RING_RATIO,
        }
    elif profile != "frame":
        raise ValueError(f"Unknown profile {profile}")
    for sensor, cols in (("gyro", slice(0, 3)), ("acc", slice(3, 6))):
        vib = truth[f"{sensor}_vib"]
        noise = truth[f"{sensor}_noise"]
        clean = truth[f"{sensor}_true"]
        samples = measured[f"{sensor}_meas"]
        if any(x.shape != samples.shape for x in (vib, noise, clean)) or not np.allclose(
            samples, clean + vib + noise, atol=1e-12, rtol=1e-10
        ):
            raise ValueError(f"Inconsistent {sensor} decomposition for {name}")
        extra = frame_vibration(data, vib, rng)
        meta["summary"][f"{sensor}_frame_rms"] = rms(extra)
        if profile == "ringdown":
            wave = pulses[:, cols]
            transient = wave * (RING_RATIO * rms(vib) / rms(wave))
            extra += transient
            meta["summary"][f"{sensor}_ringdown_rms"] = rms(transient)
        truth[f"{sensor}_vib"] = vib + extra
        measured[f"{sensor}_meas"] = samples + extra
        meta["summary"][f"{sensor}_vib_rms"] = rms(vib + extra)

    folder = out / group
    folder.mkdir(parents=True, exist_ok=True)
    for kind, fields in (("input", measured), ("truth", truth)):
        fields["meta"] = json.dumps(meta, allow_nan=False)
        np.savez_compressed(folder / f"{name}_{kind}.npz", **fields)


def generate(source, out, seed, profile="ringdown"):
    if out.exists():
        raise FileExistsError(f"Choose a new output directory: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    # Publish only complete input/truth sets, with a portable description.
    with TemporaryDirectory(dir=out.parent) as tmp:
        staging = Path(tmp)
        for name in CASES:
            generate_case(source, staging, name, seed, profile)
        guide = Path(__file__).with_name("README.md").read_text(encoding="utf-8")
        (staging / "README.md").write_text(f"Profile: {profile} · Seed: {seed}\n\n" + guide, encoding="utf-8")
        staging.rename(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("data/baseline/common_scoring"))
    parser.add_argument("--profile", choices=("frame", "ringdown"), default="ringdown")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--seed", type=int, default=261)
    args = parser.parse_args()
    if args.out is None:
        args.out = Path("data/advanced") / args.profile
    try:
        generate(args.source, args.out, args.seed, args.profile)
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))
    print(f"Wrote {len(CASES)} input/truth pairs and README.md to {args.out}")
