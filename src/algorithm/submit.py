"""Generate shared-scoring submissions from the project filter or B0/B1."""

import argparse
from dataclasses import replace
from pathlib import Path

import numpy as np

from src.algorithm.filter import METHODS, FilterSpec, filter_dataset
from src.evaluator.metrics import baseline_b1
from src.evaluator.submission import (
    INTERFACE_VERSIONS, SubmissionInfo, find_inputs, interface_version, output_filename, validate_submission,
)
from src.imu_data import PROJECT_CONFIG, load_config, read_input, save_shared_output


def degraded_motor_speed(speed, fs):
    delay = round(0.002 * fs)
    delayed = speed[np.maximum(np.arange(len(speed)) - delay, 0)]
    noise = np.random.default_rng(0).standard_normal(speed.shape)
    return delayed * (1 + 0.01 * noise)


def generate_submissions(data, out, method, config, team, method_name=None, *, version=None, degraded_rpm=False):
    version = interface_version(config, version)
    if method == "project":
        spec = FilterSpec(**config["filter"])
        cutoff = config.get("shared_evaluation", {}).get("cutoff_hz")
        if spec.method == "rls" and cutoff is not None:
            spec = replace(spec, cutoff_hz=cutoff)
    elif method in ("b0", "b1"):
        spec = None
    else:
        spec = FilterSpec(method, cutoff_hz=40.0 if method == "lowpass" else None)
    uses_rpm = spec is not None and spec.method in ("notch", "rls")
    info = SubmissionInfo(
        team, method_name or (spec.method if method == "project" else method),
        uses_rpm, version, "degraded" if degraded_rpm else "nominal",
    )
    metadata = info.as_metadata()
    validate_submission(metadata, version)

    inputs = find_inputs(data)
    protected = {
        name.resolve()
        for path in inputs
        for name in (path, path.with_name(path.name.removesuffix("_input.npz") + "_truth.npz"))
    }
    written = {}
    for input_path in inputs:
        measured = read_input(input_path)
        destination = out / output_filename(input_path, measured.meta)
        resolved = destination.resolve()
        if resolved in protected:
            raise ValueError(f"Submission path would overwrite dataset file {destination}")
        if resolved in written:
            raise ValueError(f"Multiple inputs map to {destination}")
        if method == "b0":
            values = measured.samples
        elif method == "b1":
            values = baseline_b1(measured.samples, measured.fs)
        else:
            if degraded_rpm:
                measured = replace(measured, motor_speed=degraded_motor_speed(measured.motor_speed, measured.fs))
            values = filter_dataset(measured, spec)
        if values.shape != measured.samples.shape:
            raise ValueError(f"Filtered samples must align with {input_path}")
        save_shared_output(destination, values, metadata)
        written[resolved] = destination
    return list(written.values())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--team", required=True)
    parser.add_argument("--method", choices=("project", "b0", "b1", *METHODS), default="project")
    parser.add_argument("--method-name", help="Name to report for this set of outputs")
    parser.add_argument("--config", type=Path, default=PROJECT_CONFIG)
    parser.add_argument("--interface-version", choices=INTERFACE_VERSIONS)
    parser.add_argument("--degraded-rpm", action="store_true")
    args = parser.parse_args(argv)
    try:
        written = generate_submissions(
            args.data, args.out, args.method, load_config(args.config), args.team, args.method_name,
            version=args.interface_version, degraded_rpm=args.degraded_rpm,
        )
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(2, f"{parser.prog}: {error}\n")
    print(f"Wrote {len(written)} submissions to {args.out}")


if __name__ == "__main__":
    main()
