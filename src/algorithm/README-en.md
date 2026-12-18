# Team 1C · Adaptive three-branch FIR filtering for IMU signals

Strong smoothing reduces vibration during hover but can delay control signals during a turn. **Motion FIR** estimates motion independently on each axis and blends three filter responses. One axis can track a rapid change while the other two remain smooth.

## Data and signal flow

Read `gyro_meas` (rad/s), `acc_meas` (m/s²) and `meta.fs` from the input following the [COMMON interface](../../docs/interface.md). Each row contains the three gyroscope axes followed by the three accelerometer axes. Preserve the sample count, axis order and units.

Our previous RLS filter predicted harmonics from motor speeds. Missing or delayed RPM samples could shift the predicted phase. The new `motion_fir` processes only the six IMU channels. The shared file retains `motor_speed`, but the filter ignores it and declares `uses_rpm=false`. Only scoring requires ground truth.

```text
                     ┌── Slow FIR ────┐
Per-axis IMU input ──┼── Middle FIR ──┼── Blend using E ── Output
                     ├── Fast FIR ────┘         ↑
                     └── 2–18 Hz → Square → Smooth E
```

## 1. Three causal filters

Each branch outputs a weighted sum of the current and previous samples.

$$
y_i[n]=\sum_{k=0}^{N_i-1}h_i[k]x[n-k],\qquad \sum_k h_i[k]=1.
$$

The coefficients sum to one to preserve constants such as gravity during hover. The first sample initializes the history. Window length describes the history available to the filter. M2 measures delay separately.

| Branch | History | Taps at 2 kHz | c (Hz) | p | f₀ (Hz) | P | B |
|---|---:|---:|---:|---:|---:|---:|---:|
| Slow | 200 ms | 401 | 6 | 6 | 48 | 10 | 50 |
| Middle | 150 ms | 301 | 16 | 7 | 30 | 4 | 40 |
| Fast | 150 ms | 301 | 25 | 7 | 30 | 4 | 40 |

The [design function](predictive.py) selects coefficients by weighted least squares. Each branch with frequency response $H(f)$ minimizes

$$
\sum_f W_m(f)|H(f)-e^{j2\pi f\delta}|^2+W_n(f)|H(f)|^2,
\qquad \delta=0.00025\ \mathrm{s}.
$$

The weight $W_m=(c/\max(f,1.5))^p$ favors low-frequency motion. Below $f_0$, $W_n=1$. At and above $f_0$, $W_n=1+P+B/(1+(f/85)^8)^2$ limits noise transmission. The parameter $c$ controls weighting and does not specify a −3 dB cutoff.

At initialization, an inverse FFT converts the spectral weights into a Toeplitz system. Causal coefficients approximate the target phase lead of 0.25 ms using only current and past samples. Each axis requires three convolutions and a few state updates per sample.

## 2. Motion estimation and blending

Let $b[n]$ be the output of a 2–18 Hz Butterworth band-pass filter designed with `butter(3, ..., output="sos")`. Starting at $E[-1]=0$, update

$$
\alpha=1-e^{-1/(0.025f_s)},\qquad
E[n]=(1-\alpha)E[n-1]+\alpha b[n]^2.
$$

With $g(T)=E/(E+T^2)$, compute the output in two stages.

$$
v=y_{mid}+g(T_2)(y_{fast}-y_{mid}),\qquad
y=y_{slow}+g(T_1)(v-y_{slow}).
$$

| Sensor | T₁ | T₂ |
|---|---:|---:|
| Gyro | 0.002 rad/s | 0.35 rad/s |
| Accelerometer | 0.02 m/s² | 3.5 m/s² |

At $E=T_1^2$, the slow branch contributes 50%. When $E$ greatly exceeds $T_2^2$, the output approaches the fast branch. All flights use the same thresholds. Scrub through the [interactive example](../../index-en.html#filter) to see the weights change.

## 3. Run and verify

Use Python ≥ 3.10 from the repository root. Prepare data using the [generator guide](../data_generator/README-en.md).

```bash
python -m pip install -r requirements.txt
python -m src.algorithm.filter --method motion_fir \
  --input data/advanced/ringdown/test/demo_input.npz --output tmp/demo_filtered.npz
python -m src.algorithm.submit --team 1C --method project \
  --data data/advanced/ringdown --out tmp/submissions/ringdown
python -m src.evaluator.score --team-data --data data/advanced/ringdown \
  --submission tmp/submissions/ringdown --out tmp/ringdown.csv
python -m unittest discover -s tests
```

Use `filter` for local output and `submit` for the shared format with `gyro_filt`, `acc_filt` and 0.2.4 metadata. For streaming, keep the same `CausalImuFilter` between blocks and reset it for each new recording. The [tests](../../tests/test_motion_fir.py) cover sample-by-sample processing, changes to future data, zero RPM and constant inputs.

## 4. Selection and limitations

Across 136 configurations including controls, we maximized M2 and M3 passes before minimizing mean gyroscope M1 on ten tuning flights. The [locked configuration](../../artifacts/cross_test/locked.json) passed 10/10 with M1 of 0.2198 °/s. Removing the middle branch reduced this to 6/10.

On 15 test flights, mean gyroscope M1 was 0.2375 °/s versus 1.1093 °/s for RLS + LP100. Both passed 15/15. On COMMON, FIR passed 4/4 with mean M1 of 0.1412 °/s. RLS had lower M1 on the straight flight. FIR preserves static bias and may mistake low-frequency vibration for motion. These simulations do not measure computation time on flight hardware.

See the [per-flight report](../../reports/cross_test-en.md) and [M0–M3 definitions](../../docs/shared-evaluation-en.md).
