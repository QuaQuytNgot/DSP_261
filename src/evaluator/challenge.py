"""Reproduce the 1C filter experiments with the shared 0.2.4 scorer."""

import argparse
import csv
import hashlib
import json
from io import BytesIO
from pathlib import Path
from statistics import mean
from zipfile import ZipFile

from src.algorithm.filter import FilterSpec, filter_dataset
from src.algorithm.predictive import SELECTED
from src.evaluator.filter_trials import TRIALS, candidate
from src.evaluator.metrics import score_sensors
from src.evaluator.score import _sensor_row, write_csv
from src.evaluator.submission import SubmissionInfo
from src.imu_data import load_config, read_input, read_scoring_truth

DRIVE = Path("tmp/cross/1A")
ARCHIVE = Path("advanced_dataset_cross_test.zip")
RING = Path("data/advanced/ringdown")
COMMON = Path("data/baseline/common_scoring")
RESULTS = Path("artifacts/cross_test")


def cases(split):
    if split not in ("common", "test", "tune"):
        raise ValueError(f"Invalid split: {split}")
    if split == "common":
        for name in ("hover", "line", "circle", "demo"):
            yield f"COMMON/{name}", COMMON / (name + "_input.npz")
        return
    prefix = "t" if split == "tune" else "e"
    for effect in ("resonance_drift", "rpm_telemetry"):
        files = sorted((DRIVE / effect).glob(prefix + "[1-4]_*_input.npz"))
        if [p.name[:2] for p in files] != [prefix + str(i) for i in range(1, 5)]:
            raise ValueError(f"Missing 1A files for {effect}/{split}")
        for p in files:
            yield "1A/" + effect + "/" + p.name.removesuffix("_input.npz"), p
    for name in (("hover", "line") if split == "tune" else ("circle", "demo")):
        yield f"1C/ringdown/{name}", RING / split / (name + "_input.npz")


def recordings(split):
    for name, path in cases(split):
        measured = read_input(path)
        if name.startswith("1A/"):
            expected = "tune" if split == "tune" else "eval"
            if measured.meta.get("group") != expected:
                raise ValueError(f"Wrong split for {name}")
        truth_path = path.with_name(path.name.removesuffix("_input.npz") + "_truth.npz")
        yield name, measured, read_scoring_truth(truth_path, measured)

    if split == "test":
        with ZipFile(ARCHIVE) as archive:
            names = sorted(n for n in archive.namelist() if n.endswith("_input.npz"))
            if len(set(names)) != 5 or len(names) != 5:
                raise ValueError("Expected five 1B inputs including ADV-V01")
            for name in names:
                base = name.removesuffix("_input.npz")
                measured = read_input(BytesIO(archive.read(name)))
                truth = read_scoring_truth(BytesIO(archive.read(base + "_truth.npz")), measured)
                yield "1B/" + base.removeprefix("advanced/"), measured, truth


def evaluate(name, data, truth, method, values):
    scores = score_sensors(data.samples, values, truth, data.fs)
    info = SubmissionInfo("1C", method, method in ("rls100", "nlms", "ewrls"), "0.2.4")
    return [_sensor_row(name, info, sensor, score) for sensor, score in scores.items()]


def tune(methods):
    dataset = list(recordings("tune"))
    for method in methods:
        rows = []
        for name, data, truth in dataset:
            if data.meta.get("group") != "tune":
                raise ValueError(f"Not tuning data: {name}")
            rows.extend(evaluate(name, data, truth, method, candidate(method, data)))
        write_csv(Path("tmp/cross/tune") / f"{method}.csv", rows)
        gyro = rows[::2]
        print(method, sum(r["eligible"] == "yes" for r in gyro),
              round(mean(r["M1"] for r in gyro), 5), [round(r["M1"], 3) for r in gyro], flush=True)


def verify_drive():
    manifest = (DRIVE / "MANIFEST.sha256").read_text().splitlines()
    expected = {}
    for line in manifest:
        digest, path = line.split(maxsplit=1)
        expected[DRIVE / path.lstrip("*")] = digest
    files = set(DRIVE.glob("*/*.npz"))
    if len(files) != 32 or files != expected.keys():
        raise ValueError("Expected 32 Team 1A NPZ files matching the manifest")
    for path in files:
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected[path]:
            raise ValueError(f"Checksum mismatch: {path}")


def select():
    all_rows = []
    summary = []
    expected = {name for name, _ in cases("tune")}
    for trial in TRIALS:
        with (Path("tmp/cross/tune") / f"{trial}.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        gyro = [row for row in rows if row["sensor"] == "gyro"]
        if len(rows) != 20 or {(r["dataset"], r["sensor"]) for r in rows} != {
            (name, sensor) for name in expected for sensor in ("gyro", "acc")
        }:
            raise ValueError(f"Incomplete tuning run: {trial}")
        summary.append((trial, sum(r["eligible"] == "yes" for r in gyro),
                        mean(float(r["M1"]) for r in gyro)))
        all_rows.extend(rows)
    summary.sort(key=lambda x: (-x[1], x[2]))
    write_csv(RESULTS / "tuning.csv", all_rows)
    with (RESULTS / "selection.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("trial", "gyro_pass", "gyro_M1"))
        writer.writerows(summary)
    winner = summary[0][0]
    if winner != lock()["trial"]:
        raise ValueError(f"Tuning winner {winner} differs from the deployed filter")
    (RESULTS / "locked.json").write_text(json.dumps(lock(), indent=2) + "\n")
    print("Selected", summary[0])


def lock():
    params = ("slow", "fast", "level", "clip", "middle", "high", "edge", "lead", "boost")
    trial = "blend_" + "_".join(str(SELECTED.get(k, 0)) for k in params)
    return {"trial": trial, "method": "motion_fir", "uses_rpm": False, "parameters": SELECTED}


def cross_test():
    spec = FilterSpec(**load_config()["filter"])
    frozen = json.loads((RESULTS / "locked.json").read_text())
    if frozen != lock() or spec != FilterSpec("motion_fir"):
        raise ValueError("The configured method must match the tuning lock")
    for split in ("tune", "common", "test"):
        rows = []
        for name, data, truth in recordings(split):
            filtered = filter_dataset(data, spec)
            result = evaluate(name, data, truth, spec.method, filtered)
            print(name, result[0]["eligible"], round(result[0]["M1"], 5), flush=True)
            rows.extend(result)
            for method in ("B0", "B1", "rls100"):
                rows.extend(evaluate(name, data, truth, method, candidate(method, data)))
        write_csv(RESULTS / f"{split}.csv", rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("tune", "test"))
    args = parser.parse_args()
    verify_drive()
    if args.stage == "tune":
        tune(TRIALS)
        select()
    else:
        cross_test()
