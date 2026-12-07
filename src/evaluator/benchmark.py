"""Tune causal filters on development flights and score frozen choices on holdout flights."""

import argparse
import os
import platform
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import numpy as np
import scipy

from src.algorithm.filter import CausalImuFilter, FilterSpec, filter_dataset
from src.evaluator.evaluate import ImuEvaluator
from src.imu_data import PROJECT_CONFIG, load_config, read_input, read_truth, save_json


def _cases(split):
    return [(trajectory, seed) for trajectory in split["trajectories"] for seed in split["seeds"]]


def _case_name(trajectory, seed):
    return f"{trajectory}_s{seed}"


def _data_paths(directory, trajectory, seed):
    prefix = _case_name(trajectory, seed)
    return directory / f"{prefix}_input.npz", directory / f"{prefix}_truth.npz"


def _prepare_missing(directory, cases, generator_root):
    missing = [case for case in cases if not all(path.is_file() for path in _data_paths(directory, *case))]
    if not missing:
        return
    if generator_root is None:
        raise FileNotFoundError(f"Missing {len(missing)} dataset pairs in {directory}. Supply --generator-root to generate them.")
    directory.mkdir(parents=True, exist_ok=True)

    def generate(case):
        trajectory, seed = case
        with TemporaryDirectory(dir=directory) as temporary:
            prefix = Path(temporary).resolve() / _case_name(trajectory, seed)
            subprocess.run(
                [
                    sys.executable, "-B", "-m", "src.data_generator.generate",
                    "--config", f"configs/traj/{trajectory}.yaml",
                    "--seed", str(seed), "--out", str(prefix),
                ],
                cwd=generator_root,
                check=True,
            )
            for output in _data_paths(directory, trajectory, seed):
                prefix.with_name(output.name).replace(output)

    with ThreadPoolExecutor(max_workers=4) as workers:
        list(workers.map(generate, missing))


def _load_case(directory, case, version):
    input_path, truth_path = _data_paths(directory, *case)
    measured = read_input(input_path)
    trajectory, seed = case
    if (measured.meta.get("name"), measured.meta.get("seed"), measured.meta.get("version")) != (
        trajectory, seed, version
    ):
        raise ValueError(f"{input_path} metadata does not match the benchmark case")
    return measured, read_truth(truth_path, measured)


def _candidates(grid):
    cutoffs = grid["cutoff_hz"]
    specs = [FilterSpec("raw")] + [FilterSpec("lowpass", cutoff_hz=frequency) for frequency in cutoffs]
    for bandwidth in grid["bandwidth_hz"]:
        specs.extend(FilterSpec("notch", cutoff_hz=frequency, bandwidth_hz=bandwidth) for frequency in (None, *cutoffs))
    for ridge in grid["ridge"]:
        specs.extend(FilterSpec("rls", cutoff_hz=frequency, ridge=ridge) for frequency in (None, *cutoffs))
    return specs


def _score_cases(directory, cases, specs, version):
    scores = {spec: {} for spec in specs}
    for case in cases:
        print(f"Scoring {_case_name(*case)} with {len(specs)} configurations", flush=True)
        measured, truth = _load_case(directory, case, version)
        evaluator = ImuEvaluator(measured, truth)
        stages = {}
        for spec in specs:
            if spec.method in ("notch", "rls"):
                base = replace(spec, cutoff_hz=None)
                if base not in stages:
                    stages[base] = filter_dataset(measured, base)
                filtered = stages[base]
                if spec.cutoff_hz is not None:
                    filtered = filter_dataset(replace(measured, samples=filtered), FilterSpec("lowpass", spec.cutoff_hz))
            else:
                filtered = filter_dataset(measured, spec)
            result = evaluator.score(filtered)
            if not evaluator.motion.any():
                result["hover"] = evaluator.hover_diagnostics(filtered)
            scores[spec][_case_name(*case)] = result
    return scores


def _p95_absolute_lag(cases):
    lag = [abs(item["lag_ms"]) for result in cases.values() for item in result["lag"]]
    return float(np.percentile(lag, 95)) if lag else None


def _summarize(cases):
    result = {"motion_p95_abs_lag_ms": _p95_absolute_lag(cases)}
    for scope in ("all", "first_second", "motion"):
        scores = [case[scope] for case in cases.values() if case[scope] is not None]
        for key in ("mean_delta_snr_db", "gyro_mean_delta_snr_db", "acc_mean_delta_snr_db"):
            result[f"{scope}_{key}"] = float(np.mean([score[key] for score in scores])) if scores else None
    return result


def _timing(measured, spec):
    count = min(2000, len(measured.t) // 2)
    start = len(measured.t) // 2
    causal = CausalImuFilter(measured.fs, spec, measured.meta.get("common"))
    causal.process(measured.samples[:start], measured.motor_speed[:start])
    elapsed = np.empty(count)
    wall_start = perf_counter_ns()
    for index in range(count):
        row = slice(start + index, start + index + 1)
        sample_start = perf_counter_ns()
        causal.process(measured.samples[row], measured.motor_speed[row])
        elapsed[index] = perf_counter_ns() - sample_start
    wall_seconds = (perf_counter_ns() - wall_start) / 1e9
    return {
        "samples_per_second": count / wall_seconds,
        "p95_compute_us": float(np.percentile(elapsed, 95) / 1000),
        "samples": count,
    }


def _choose(rows, tie_db):
    eligible = [row for row in rows if row["eligible"]]
    if not eligible:
        return None
    best_snr = max(row["development"]["motion_mean_delta_snr_db"] for row in eligible)
    tied = [row for row in eligible if row["development"]["motion_mean_delta_snr_db"] >= best_snr - tie_db]
    return min(
        tied,
        key=lambda row: (
            row["development"]["motion_p95_abs_lag_ms"],
            -row["development"]["motion_mean_delta_snr_db"],
            -row["timing"]["samples_per_second"],
        ),
    )


def _cpu_model():
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.is_file():
        for line in cpuinfo.read_text(encoding="utf-8").splitlines():
            key, _, value = line.partition(":")
            if key.strip() == "model name":
                return value.strip()
    return platform.processor() or platform.machine()


def benchmark(directory, config, generator_root):
    settings = config["evaluation"]
    version = config["data"]["baseline_version"]
    development = _cases(settings["development"])
    holdout = _cases(settings["holdout"])
    if {case[0] for case in development} & {case[0] for case in holdout}:
        raise ValueError("Development and holdout must have distinct trajectory names")
    _prepare_missing(directory, development + holdout, generator_root)
    specs = _candidates(settings["grid"])
    development_scores = _score_cases(directory, development, specs, version)
    timing_case = next((case for case in development if case[0] == "circle"), development[0])
    measured, _ = _load_case(directory, timing_case, version)
    rows = []
    for spec in specs:
        summary = _summarize(development_scores[spec])
        timing = _timing(measured, spec)
        lag = summary["motion_p95_abs_lag_ms"]
        eligible = (
            spec.method != "raw"
            and lag is not None
            and lag <= settings["delay_limit_ms"]
            and timing["samples_per_second"] >= settings["min_samples_per_second"]
        )
        rows.append({"filter": asdict(spec), "development": summary, "timing": timing, "eligible": eligible})
    winner = _choose(rows, settings["tie_db"])
    finalists = [FilterSpec("raw")]
    for method in ("lowpass", "notch", "rls"):
        if winner and winner["filter"]["method"] == method:
            family = winner
        else:
            family = _choose([row for row in rows if row["filter"]["method"] == method], settings["tie_db"])
        if family:
            finalists.append(FilterSpec(**family["filter"]))
    holdout_scores = _score_cases(directory, holdout, finalists, version)
    return {
        "baseline_version": version,
        "baseline_revision": config["data"]["baseline_revision"],
        "environment": {
            "cpu": _cpu_model(),
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "openblas_num_threads": os.environ.get("OPENBLAS_NUM_THREADS"),
            "omp_num_threads": os.environ.get("OMP_NUM_THREADS"),
        },
        "protocol": settings,
        "timing_case": _case_name(*timing_case),
        "winner": winner["filter"] if winner else None,
        "development": rows,
        "finalists": [
            {
                "filter": asdict(spec),
                "development_cases": development_scores[spec],
                "holdout_summary": _summarize(holdout_scores[spec]),
                "holdout_cases": holdout_scores[spec],
            }
            for spec in finalists
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/baseline/generated"))
    parser.add_argument("--generator-root", type=Path)
    parser.add_argument("--config", type=Path, default=PROJECT_CONFIG)
    parser.add_argument("--output", type=Path, default=Path("artifacts/imu_benchmark.json"))
    args = parser.parse_args()
    try:
        result = benchmark(args.data_dir, load_config(args.config), args.generator_root)
        save_json(args.output, result)
        print(f"Selected {result['winner']}. Results written to {args.output}")
    except (OSError, KeyError, TypeError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(2, f"{parser.prog}: {error}\n")


if __name__ == "__main__":
    main()
