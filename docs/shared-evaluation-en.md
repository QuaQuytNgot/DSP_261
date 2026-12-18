# Shared UAV IMU evaluation

The default scorer implements **0.2.4** and computes M0–M3 for both sensors. Ranking uses mean gyroscope M1 across all COMMON cases in the data directory. [Team 01 reference scorer](https://github.com/dkvippro2k5/uav-imu/blob/a46a835749869c96b4e7025134837f71d8a28acd/src/evaluator/score.py)

| Metric | Calculation |
| --- | --- |
| M0 | Signed per-axis bias after trimming 0.5 seconds at both ends |
| M1 | Apply LP80 to the full error signal, trim both ends, remove each axis mean and compute RMS across all three axes |
| M2 | Shift LP80 truth by 0–20 ms to minimize RMS against LP80 output, then use parabolic interpolation around the best delay |
| M3 | Welch output-to-input power ratio in dB across three axes from 100 Hz to `min(1000, 0.9 × fs/2)` |

LP80 is a zero-phase fourth-order 80 Hz Butterworth filter in the scorer. Gyroscope M0 and M1 use °/s and accelerometer values use m/s². The scorer recomputes B1 for each flight using a causal second-order Butterworth filter at 100 Hz for gyroscope and 50 Hz for accelerometer. Ranking requires gyroscope **M2 ≤ 3 ms** where defined and **M3 ≤ B1 M3** on every COMMON flight. Lower mean gyroscope M1 ranks higher.

## Generate and score a submission

Prepare paired `<flight>_input.npz` and `<flight>_truth.npz` files. To reproduce the reference table, generate `hover`, `line`, `circle` and `demo` with the pinned COMMON generator and default seeds. Keep these four flights in their own directory for ranking. [Generation guide](usage.md#data-generation)

Run from the repository root with the four pairs in `data/baseline/common_scoring`. This example uses `DSP_261` as the team label.

```bash
python -m src.algorithm.submit --method project \
  --team DSP_261 --data data/baseline/common_scoring --out tmp/submissions/project
python -m src.algorithm.submit --method b1 --method-name B1 \
  --team DSP_261 --data data/baseline/common_scoring --out tmp/submissions/B1
python -m src.algorithm.submit --method b0 --method-name B0 \
  --team DSP_261 --data data/baseline/common_scoring --out tmp/submissions/B0
python -m src.evaluator.score --data data/baseline/common_scoring \
  --submission tmp/submissions/project --submission tmp/submissions/B1 \
  --submission tmp/submissions/B0 \
  --out tmp/common_scores.csv
```

Use `--method b0` for raw measurements. The `project` runner uses `configs/project.yaml` and input data. The scorer reads truth. Each submission saves `gyro_filt` and `acc_filt` in sample order with shape `(N,3)` and `meta` containing `team`, `method_name`, `uses_rpm` and `interface_version`. COMMON output goes to `<flight>.npz`. Records with `meta.case` use `<case>/<flight>.npz` and are reported individually.

The CSV includes two rows per flight and a `BASELINE_AVERAGE` row for each submission containing COMMON flights. `B1_M3_db` gives the case threshold. Missing or malformed files receive a reason and `not scored` status. [Four COMMON flights](../artifacts/imu_shared_scores.csv)

## Protocol 0.2.4

The scorer accepts 0.2.3 files under 0.2.4 rules. Pass `--interface-version 0.2.3` to both commands for legacy scoring. M2 is blank when the filtered, trimmed and centered truth RMS is below 0.5 °/s for gyroscope or 0.02 m/s² for accelerometer. Only M3 then determines gyroscope eligibility.

For RPM methods, repeat submission with `--degraded-rpm`, the same `--team` and `--method-name` and a separate `--out` directory. The runner applies a 2 ms delay and 1% multiplicative Gaussian noise with seed 0 to motor speeds. Supply both directories via two `--submission` flags. Rows marked `rpm_mode=degraded` report robustness with blank `rank`. Use `--degraded-submission` for degraded results from another tool. Missing degraded results produce a reporting error and exit code 1. Nominal ranking still depends only on M1 and the M2 and M3 conditions.

## Results and figures

Team 1C uses [adaptive FIR](../src/algorithm/README-en.md) for both sensors. It declares `uses_rpm=false` and runs only in nominal mode. Tune only on team data with `group=tune` and freeze the configuration for every case. The scorer excludes cases with `meta.case` or `meta.group` from COMMON averages. For external data containing only `fs`, run separately with `--team-data` to disable ranking.

Install `requirements-demo.txt` and generate figures per flight.

```bash
python -m src.evaluator.figures --data data/baseline/common_scoring \
  --submission tmp/submissions/project --out artifacts/shared
```

See [line](../artifacts/shared/line.png), [circle](../artifacts/shared/circle.png), [demo](../artifacts/shared/demo.png) and [hover](../artifacts/shared/hover.png). Green on the M2–M3 plot indicates passing values. Keep the filter fixed for cross-testing. Include figures and CSV, mark each case as pass or fail and explain causes and proposed remedies for failures.
