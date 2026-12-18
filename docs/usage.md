# Generate, filter, and evaluate UAV IMU data

## Installation

Run the project commands from the root of `DSP_261` with Python 3.10 or newer.
Use a sibling copy of the shared generator at the revision recorded in
[project.yaml](../configs/project.yaml).

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt

git clone https://github.com/tktran05/UAV-IMU-COMMON ../UAV-IMU-COMMON
git -C ../UAV-IMU-COMMON checkout --detach c47059396fa5ee0e4bf9a5efe253c481f34eb195
```

## Data generation

Use the shared YAML trajectories or prepare one from `configs/traj/template.yaml`
in the generator checkout. Include any CSV path referenced by the YAML when
sharing the case. The shared generator reads the vehicle, sample rate, and
noise model from its `configs/common.yaml`.

```bash
dsp_project_dir="$PWD"
(
  cd ../UAV-IMU-COMMON
  python -m src.data_generator.generate \
    --config configs/traj/line.yaml --seed 5 \
    --out "$dsp_project_dir/data/baseline/generated/line_s5"
)
```

The example produces `line_s5_input.npz` and `line_s5_truth.npz`. A
`random` trajectory segment can have its own seed to keep its path fixed while
varying the file-level noise realization.

## Running the algorithm

```bash
python -m src.algorithm.filter --input data/baseline/generated/line_s5_input.npz
```

The default comes from `filter` in [project.yaml](../configs/project.yaml).
The current default is `motion_fir`, a causal adaptive FIR that does not use RPM.
Choose `--method motion_fir`, `raw`, `lowpass`, `notch`, or `rls` to run a specific family.
With an explicit `--method`, add `--cutoff-hz` to enable low-pass filtering
after notch or RLS. Set `--bandwidth-hz` for notch and `--ridge` for RLS.
Use `--block-size 1` for single-sample processing and `--output` to specify a
destination.

## Evaluation

For inter-team M0–M3 scoring and COMMON ranking, follow the
[shared evaluation guide](shared-evaluation.md).

```bash
python -m src.evaluator.evaluate \
  --input data/baseline/generated/line_s5_input.npz \
  --truth data/baseline/generated/line_s5_truth.npz \
  --filtered data/baseline/generated/line_s5_filtered.npz
```

The evaluator reports per-axis RMSE and SNR improvement, defined as
`10 log10(MSE(raw, truth) / MSE(filtered, truth))`. It uses the original time
alignment for both scores and includes the first second and maneuver intervals.
To measure signed signal delay, it applies a 30 Hz zero-phase low-pass to both
sequences inside the evaluator and searches lags within ±50 ms by normalized
correlation. Each eligible maneuver axis has variation above the configured
white-noise standard deviation. For hover runs it also reports Welch power
attenuation around the three rotor harmonics and mean vertical acceleration error.

## Benchmark

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m src.evaluator.benchmark \
  --generator-root ../UAV-IMU-COMMON \
  --data-dir data/baseline/generated \
  --output artifacts/imu_benchmark.json

python -m unittest discover -s tests -v
```

The benchmark generates missing pairs through the upstream CLI. With all pairs
already present, point `--data-dir` to them. It tunes on `hover`, `line`, and
`circle` with seeds 1–3, then scores the frozen choices on `demo` and
`csv_path` with seeds 101–103. It averages SNR improvements equally over the
six axes and then over flights with maneuver intervals. Qualifying filters meet
the 10 ms p95 signal-delay limit and sustain 2,000 samples per second on the
development benchmark. The speed measurement times 2,000 successive calls with
one sample per call after a warm-up. Among the candidates within 0.5 dB of the
best qualifying development score, lower signal delay ranks first, followed by
higher SNR improvement and processing speed.

## Compare filter versions visually

The [IMU demo](demo.md) displays time traces, Welch spectra, and error metrics
for a selected recording and time interval. Use its YAML profiles to compare
filter parameters or load saved results from a new implementation.
