"""Build static Pages data from scored CSVs and local recordings. No tuning or raw NPZ export."""

import csv
import json
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from scipy.signal import welch

from src.algorithm.filter import FilterSpec, filter_dataset
from src.evaluator.challenge import RESULTS, candidate, evaluate, lock, verify_drive
from src.evaluator.metrics import score_sensors
from src.imu_data import read_input, read_scoring_truth

WEB = Path("web")
FIELDS = ("M0_x", "M0_y", "M0_z", "M1", "M2_ms", "M3_db")
DIAGNOSTICS = {"1B/adv_hard_transition_stress", "1B/adv_hard_aggressive_mix"}


def rows(filename):
    with (RESULTS / filename).open() as stream:
        yield from csv.DictReader(stream)


def metrics(row):
    return [float(row[k]) if row[k] not in ("", None) else None for k in FIELDS] + [row["eligible"]]


def load(name, split, archive):
    team, case = name.split("/", 1)
    if team == "1B":
        return [BytesIO(archive.read(case + suffix)) for suffix in ("_input.npz", "_truth.npz")]
    root = {"1A": Path("tmp/cross/1A"), "1C": Path("data/advanced/ringdown") / split,
            "COMMON": Path("data/baseline/common_scoring")}[team]
    return [root / (case.split("/")[-1] + suffix if team == "1C" else case + suffix)
            for suffix in ("_input.npz", "_truth.npz")]


def compact(obj):
    return json.dumps(obj, separators=(",", ":"), allow_nan=False)


def signal_windows(data, arrays):
    """One second per axis, full-record Welch PSD. Round only the traces for display."""
    width = round(data.fs)
    for j in range(6):
        values = np.column_stack([x[:, j] for x in arrays])
        if j < 3:
            values = np.rad2deg(values)
        start = int(np.clip(np.argmax(abs(np.gradient(values[:, 1]))) - width // 2,
                            width, len(values) - width))
        _, density = welch(values, fs=data.fs, axis=0, nperseg=width)
        yield [start / data.fs, values[start:start + width].T.round(5).tolist(),
               (10 * np.log10(np.maximum(density.T, 1e-14))).round(2).tolist()]


def build():
    verify_drive()
    if lock() != json.loads((RESULTS / "locked.json").read_text()):
        raise ValueError("Filter configuration differs from locked.json")
    scores = {}
    for split, source in (("test", "cross_test_1C_29.csv"), ("tune", "tune.csv"), ("common", "common.csv")):
        for row in rows(source):
            entry = scores.setdefault(row["dataset"], {"split": split})
            sensor = entry.setdefault(row["sensor"], {})
            if entry["split"] != split or row["method"] in sensor or row["error"]:
                raise ValueError(row["dataset"])
            sensor[row["method"]] = metrics(row)
    folder = WEB / "signals"
    folder.mkdir(exist_ok=True)
    study = {"frame": {}, "minus": {}, "trials": sum(1 for _ in rows("selection.csv"))}
    with ZipFile("adv.zip") as archive:
        for name, entry in scores.items():
            source, reference = load(name, entry["split"], archive)
            data = read_input(source)
            truth = read_scoring_truth(reference, data)
            fir = filter_dataset(data, FilterSpec("motion_fir"))
            b1 = candidate("B1", data)
            rls = candidate("rls100", data)
            # The 29-case CSV omits RLS. Re-score it on the identical input, nominal RPM.
            for method, values in (("motion_fir", fir), ("B1", b1), ("B0", data.samples), ("rls100", rls)):
                for row in evaluate(name, data, truth, method, values):
                    result = metrics(row)
                    expected = entry[row["sensor"]].setdefault(method, result)
                    if expected[-1] != result[-1]:
                        raise ValueError((name, method, row["sensor"]))
                    np.testing.assert_allclose(np.array(expected[:-1], float),
                                               np.array(result[:-1], float), atol=1e-7, err_msg=name)
            if name in DIAGNOSTICS:
                reference.seek(0)
                with np.load(reference, allow_pickle=False) as fields:
                    clean = data.samples - np.column_stack([fields["gyro_inject"], fields["acc_inject"]])
                alt = filter_dataset(replace(data, samples=clean), FilterSpec("motion_fir"))
                study["minus"][name] = score_sensors(clean, alt, truth, data.fs)["gyro"].m1
            if name.startswith("1C/") and entry["split"] == "test":
                flight = name.split("/")[-1]
                path = Path("data/advanced/frame/test")
                frame = read_input(path / (flight + "_input.npz"))
                actual = read_scoring_truth(path / (flight + "_truth.npz"), frame)
                np.testing.assert_array_equal(actual, truth)
                filtered = filter_dataset(frame, FilterSpec("motion_fir"))
                study["frame"][flight] = score_sensors(frame.samples, filtered, actual, frame.fs)["gyro"].m1
            entry["fs"] = data.fs
            entry["file"] = name.replace("/", "-") + ".js"
            windows = list(signal_windows(data, (data.samples, truth, b1, fir, rls)))
            (folder / entry["file"]).write_text(f'signals[{compact(name)}]={compact(windows)};\n')
            print(name, data.fs)
    (WEB / "scores.js").write_text(f"const scores={compact(scores)};\nconst study={compact(study)};\n")


if __name__ == "__main__":
    build()
