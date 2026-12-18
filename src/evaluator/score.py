"""Score shared submissions and rank complete COMMON gyro results."""

import argparse
import csv
import io
import sys
from pathlib import Path
from statistics import mean
from zipfile import BadZipFile

from src.evaluator.metrics import gyro_eligible, score_sensors
from src.evaluator.submission import (
    INTERFACE_VERSIONS, find_inputs, interface_version, output_filename, validate_submission,
)
from src.imu_data import (
    PROJECT_CONFIG, atomic_output, load_config, read_input, read_input_metadata, read_scoring_truth, read_shared_output,
)


CSV_FIELDS = (
    "dataset", "team", "method", "sensor", "M0", "M0_x", "M0_y", "M0_z", "M1",
    "M2_ms", "M3_db", "eligible", "error", "uses_rpm", "rpm_mode", "B1_M3_db", "rank",
)
DATA_ERRORS = (OSError, KeyError, TypeError, ValueError, BadZipFile, EOFError)


def _identity(info):
    return {
        "team": info.team,
        "method": info.method_name,
        "uses_rpm": "true" if info.uses_rpm else "false",
        "rpm_mode": info.rpm_mode,
    }


def _sensor_row(dataset, info, sensor, metrics):
    x, y, z = (float(value) for value in metrics.bias)
    eligible = ""
    if sensor == "gyro" and info.rpm_mode == "nominal":
        eligible = "yes" if gyro_eligible(metrics) else "no"
    return {
        "dataset": dataset, **_identity(info), "sensor": sensor,
        "M0": (x + y + z) / 3, "M0_x": x, "M0_y": y, "M0_z": z,
        "M1": metrics.m1, "M2_ms": metrics.m2_ms, "M3_db": metrics.m3_db,
        "B1_M3_db": metrics.b1_m3_db, "eligible": eligible,
    }


def _datasets(data, team_data):
    cases = []
    for path in find_inputs(data):
        try:
            meta = read_input_metadata(path)
            is_common = not (team_data or meta.get("case") or meta.get("group"))
        except DATA_ERRORS:
            is_common = not team_data
        cases.append((path, is_common))
    return sorted(cases, key=lambda case: not case[1])


def _evaluate_submission(submission, data, cases, version, declared_degraded):
    if not submission.is_dir():
        raise ValueError(f"Submission directory not found: {submission}")
    identity = None
    rows, common_gyro, errors = [], [], []
    expected_common = 0
    outputs = set()
    for path, is_common in cases:
        dataset = path.relative_to(data).as_posix().removesuffix("_input.npz")
        try:
            measured = read_input(path)
            filename = output_filename(path, measured.meta)
            if filename in outputs:
                raise ValueError(f"Multiple inputs share submission filename {filename}")
            outputs.add(filename)
            truth_path = path.with_name(path.name.removesuffix("_input.npz") + "_truth.npz")
            clean = read_scoring_truth(truth_path, measured)
            filtered, meta = read_shared_output(submission / filename, measured.t)
            if declared_degraded:
                meta["rpm_mode"] = "degraded"
            info = validate_submission(meta, version)
            if identity is not None and info != identity:
                raise ValueError("A submission directory must contain the same team, method and RPM mode")
            identity = info
            metrics = score_sensors(
                measured.samples, filtered, clean, measured.fs, skip_quiet_delay=(version == "0.2.4"),
            )
            gyro = _sensor_row(dataset, info, "gyro", metrics["gyro"])
            rows.extend((gyro, _sensor_row(dataset, info, "acc", metrics["acc"])))
            if is_common:
                common_gyro.append(gyro)
        except DATA_ERRORS as error:
            message = f"{submission.name}/{dataset}: {error}"
            errors.append(message)
            rows.append({"dataset": dataset, "eligible": "not scored", "error": message})
        expected_common += int(is_common)

    summary = None
    if expected_common:
        complete = len(common_gyro) == expected_common
        summary = {
            "dataset": "BASELINE_AVERAGE",
            "sensor": "gyro",
            "M1": mean(row["M1"] for row in common_gyro) if complete else None,
            "eligible": "not scored",
        }
        if identity is not None:
            summary.update(_identity(identity))
        if not complete:
            summary["error"] = "COMMON dataset missing or invalid"
        elif identity.rpm_mode == "degraded":
            summary.update(eligible="", error="Degraded RPM robustness result")
        else:
            passed = all(row["eligible"] == "yes" for row in common_gyro)
            summary.update(eligible="yes" if passed else "no", error="" if passed else "COMMON gate failed")
    return rows, summary, errors


def score_submissions(submissions, data, version, *, degraded_submissions=(), team_data=False):
    cases = _datasets(data, team_data)
    rows, summaries, errors = [], [], []
    modes = [(path, False) for path in submissions] + [(path, True) for path in degraded_submissions]
    if len({path.resolve() for path, _ in modes}) != len(modes):
        raise ValueError("Use a different directory for each submission run")
    for path, declared_degraded in modes:
        results, summary, failures = _evaluate_submission(path, data, cases, version, declared_degraded)
        rows.extend(results)
        errors.extend(failures)
        if summary is not None:
            summaries.append(summary)

    if version == "0.2.4":
        complete_degraded = {
            (row["team"], row["method"]) for row in summaries
            if row.get("rpm_mode") == "degraded" and row["M1"] is not None
        }
        for row in summaries:
            if row.get("rpm_mode") != "nominal" or row.get("uses_rpm") != "true" or row["M1"] is None:
                continue
            if (row["team"], row["method"]) not in complete_degraded:
                reason = "Missing or invalid degraded RPM companion"
                row["error"] = reason
                errors.append(f"{row['team']}/{row['method']}: {reason}")

    ranked = sorted((row for row in summaries if row["eligible"] == "yes"), key=lambda row: row["M1"])
    previous = None
    for index, row in enumerate(ranked, start=1):
        if previous is None or row["M1"] != previous["M1"]:
            row["rank"] = index
        else:
            row["rank"] = previous["rank"]
        previous = row
    return rows + ranked + [row for row in summaries if row["eligible"] != "yes"], errors


def write_csv(path, rows):
    payload = io.StringIO(newline="")
    writer = csv.DictWriter(payload, fieldnames=CSV_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    with atomic_output(path) as stream:
        stream.write(payload.getvalue().encode("utf-8"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--submission", required=True, type=Path, action="append", help="Repeat to rank several methods")
    parser.add_argument("--degraded-submission", type=Path, action="append", default=[], help="Label a saved RPM robustness run")
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--team-data", action="store_true", help="Report all cases without COMMON ranking")
    parser.add_argument("--out", type=Path, default=Path("artifacts/results/scores.csv"))
    parser.add_argument("--config", type=Path, default=PROJECT_CONFIG)
    parser.add_argument("--interface-version", choices=INTERFACE_VERSIONS)
    args = parser.parse_args(argv)
    try:
        version = interface_version(load_config(args.config), args.interface_version)
        rows, errors = score_submissions(args.submission, args.data, version, degraded_submissions=args.degraded_submission, team_data=args.team_data)
        write_csv(args.out, rows)
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(2, f"{parser.prog}: {error}\n")
    print(f"Interface {version}. Wrote {args.out}")
    for row in rows:
        if row["dataset"] == "BASELINE_AVERAGE":
            value = f"{row['M1']:.5g} deg/s" if row["M1"] is not None else "n/a"
            status = f"rank {row['rank']}" if "rank" in row else row.get("error", "")
            print(f"  {row.get('team', '')} {row.get('method', '')} | COMMON M1 {value} | {status}")
    for error in errors:
        print(f"Submission error: {error}", file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
