# Team 1C · IMU filtering on the 1A, 1B and 1C challenges

**Selected filter** `motion_fir` passed **15/15 test flights** and **4/4 COMMON flights** after parameter selection. On the test set it reduced mean gyroscope M1 by 78.6% relative to RLS + LP100. Both B1 and RLS + LP100 also passed all 15 flights. The main gain was lower motion error.

| Dataset | Flights | B1 gyro M1 | RLS + LP100 gyro M1 | Adaptive gyro M1 | Adaptive accel M1 |
|---|---:|---:|---:|---:|---:|
| 1A · eval | 8 | 1.6586 | 1.6591 | 0.2647 | 0.0414 |
| 1B · full ZIP | 5 | 0.5418 | 0.5409 | 0.2120 | 0.0686 |
| 1C · ringdown test | 2 | 0.3314 | 0.3307 | 0.1922 | 0.0107 |
| **All test flights** | **15** | **1.1094** | **1.1093** | **0.2375** | **0.0464** |
| COMMON | 4 | 0.1941 | 0.1918 | 0.1412 | 0.0089 |
| Tuning 1A + 1C | 10 | 1.3189 | 1.3320 | 0.2198 | 0.0366 |

Gyroscope M1 uses °/s and accelerometer M1 uses m/s². Each case has equal weight. Only COMMON counts toward ranking under protocol 0.2.4. The two 1C test flights were previously used to check the generator. All 15 test flights were held out during this algorithm selection. We group ADV-V01 with 1B because it was distributed in their ZIP.

## Why adaptive FIR?

Each axis uses three causal FIR filters. Frequency-weighted least squares determines coefficients that sum to one to preserve DC. Current and previous samples approximate a target phase lead of 0.25 ms. Only coefficient design uses the FFT. The filter ignores RPM, case names, noise parameters and truth, so the final method needs no degraded RPM run.

On each axis, apply a 2–18 Hz band-pass filter and exponentially average its squared output with a 25 ms time constant to estimate motion energy E. With g(T) = E / (E + T²), the output is

```text
moving = mid + g(high) × (fast − mid)
output = slow + g(level) × (moving − slow)
```

Gyroscope thresholds are 0.002 and 0.35 rad/s. Accelerometer thresholds are 0.02 and 3.5 m/s². One axis can follow rapid rotation while another retains strong smoothing. Every case uses the [same parameters](../artifacts/cross_test/locked.json).

## Selection on ten tuning flights

We tested 136 configurations including controls on t1–t4 from both 1A challenges and hover and line from 1C ringdown. We maximized gyroscope passes, then minimized mean gyroscope M1 among the candidates.

| Selected configurations | Passes | Gyro M1 (°/s) |
|---|---:|---:|
| B0 | 0/10 | 0.9587 |
| B1 | 10/10 | 1.3189 |
| RLS + LP100 | 10/10 | 1.3320 |
| Block RLS with forgetting factor | 10/10 | 2.3742 |
| RPM-based NLMS + LP100 | 10/10 | 1.4214 |
| Constant velocity Kalman, ratio 10⁹ | 6/10 | 0.6633 |
| Middle FIR branch only | 10/10 | 0.3467 |
| Without middle branch | 6/10 | 0.2683 |
| Without phase lead on middle and fast branches | 10/10 | 0.2379 |
| Without extra noise weights on those two branches | 10/10 | 0.3011 |
| **All three branches** | **10/10** | **0.2198** |

See the [selection table](../artifacts/cross_test/selection.csv) and [per-trial M0–M3 scores](../artifacts/cross_test/tuning.csv). The `blend` code lists slow, fast, level, clip, middle, high, edge, lead and boost in that order. Missing trailing parameters take their defaults from the code.

## Per-flight results

PASS requires gyroscope M3 at or below B1 on the same recording and M2 ≤ 3 ms when measurable. A dash marks undefined M2. Zero indicates the best match lies at the lower boundary of the 0–20 ms search. Individual frequencies can still experience delay. M0 and all accelerometer metrics are descriptive only.

### [Held-out test · full CSV](../artifacts/cross_test/test.csv)

| Flight | M1 gyro (°/s) | M2 (ms) | M3 (dB) | B1 M3 (dB) | Verdict |
|---|---:|---:|---:|---:|---|
| 1A/resonance_drift/e1_lemniscate | 0.2164 | 0.000 | -18.51 | -15.58 | PASS |
| 1A/resonance_drift/e2_spin_climb | 0.1740 | 0.000 | -18.20 | -14.32 | PASS |
| 1A/resonance_drift/e3_random | 0.1831 | 0.000 | -17.34 | -14.19 | PASS |
| 1A/resonance_drift/e4_side_osc | 0.4812 | 0.000 | -20.69 | -17.74 | PASS |
| 1A/rpm_telemetry/e1_lemniscate | 0.2188 | 0.000 | -18.78 | -15.94 | PASS |
| 1A/rpm_telemetry/e2_spin_climb | 0.1759 | 0.000 | -18.40 | -14.07 | PASS |
| 1A/rpm_telemetry/e3_random | 0.1840 | 0.000 | -17.49 | -14.15 | PASS |
| 1A/rpm_telemetry/e4_side_osc | 0.4842 | 0.000 | -20.86 | -18.14 | PASS |
| 1C/ringdown/circle | 0.0794 | 2.053 | -22.67 | -9.00 | PASS |
| 1C/ringdown/demo | 0.3049 | 0.000 | -17.86 | -9.63 | PASS |
| 1B/ADV-V01/motor_mismatch | 0.0512 | 2.266 | -23.85 | -9.14 | PASS |
| 1B/adv_easy_hover | 0.0533 | — | -28.38 | -9.07 | PASS |
| 1B/adv_hard_aggressive_mix | 0.6663 | 0.000 | -14.95 | -9.83 | PASS |
| 1B/adv_medium_straight_roll | 0.2497 | 0.000 | -16.24 | -9.10 | PASS |
| 1B/adv_none_hover | 0.0397 | — | -28.31 | -8.84 | PASS |

### [COMMON · full CSV](../artifacts/cross_test/common.csv)

| Flight | M1 gyro (°/s) | M2 (ms) | M3 (dB) | B1 M3 (dB) | Verdict |
|---|---:|---:|---:|---:|---|
| COMMON/hover | 0.0410 | — | -28.70 | -8.75 | PASS |
| COMMON/line | 0.1456 | 0.000 | -24.42 | -9.44 | PASS |
| COMMON/circle | 0.0758 | 2.092 | -22.73 | -9.03 | PASS |
| COMMON/demo | 0.3024 | 0.000 | -17.88 | -9.66 | PASS |

### [Tuning · full CSV](../artifacts/cross_test/tune.csv)

| Flight | M1 gyro (°/s) | M2 (ms) | M3 (dB) | B1 M3 (dB) | Verdict |
|---|---:|---:|---:|---:|---|
| 1A/resonance_drift/t1_circle | 0.2765 | 0.000 | -19.54 | -17.24 | PASS |
| 1A/resonance_drift/t2_line_osc | 0.4730 | 0.000 | -20.41 | -17.77 | PASS |
| 1A/resonance_drift/t3_vertical_osc | 0.0759 | — | -30.69 | -14.48 | PASS |
| 1A/resonance_drift/t4_random | 0.1713 | 0.000 | -18.25 | -14.26 | PASS |
| 1A/rpm_telemetry/t1_circle | 0.2799 | 0.000 | -19.75 | -17.43 | PASS |
| 1A/rpm_telemetry/t2_line_osc | 0.4755 | 0.000 | -20.71 | -18.34 | PASS |
| 1A/rpm_telemetry/t3_vertical_osc | 0.0766 | — | -30.62 | -13.63 | PASS |
| 1A/rpm_telemetry/t4_random | 0.1723 | 0.000 | -18.44 | -14.40 | PASS |
| 1C/ringdown/hover | 0.0494 | — | -28.38 | -8.73 | PASS |
| 1C/ringdown/line | 0.1479 | 0.000 | -24.33 | -9.41 | PASS |

## Limitations and possible improvements

- **COMMON/line** was the only case where the new gyroscope M1 exceeded RLS + LP100, rising from 0.1144 to 0.1456 °/s. M3 rose from −48.68 to −24.42 dB, still below B1 at −9.44 dB. RLS benefits from accurate RPM for harmonic cancellation on COMMON. A future tuning round could test cancellation gated by RPM reliability.
- **1A** has static bias. In resonance_drift e4, gyroscope X bias was +0.486 °/s, close to B0 at +0.485 °/s. FIR preserves DC. Estimating bias during the first second of hover could help correct subsequent samples. Read M0 alongside M1 because M1 removes the mean.
- **1B hard** had the highest test M1 at 0.6663 °/s. Broadband noise at 20–450 Hz and short impulses overlap the M1 band. This could explain some remaining error and requires an isolated test. Clipping residuals during tuning reduced passes for some configurations.
- All final cases passed the gyroscope conditions. Maximum test accelerometer delay was 6.19 ms. The 3 ms limit applies only to the gyroscope. The scored method excludes the proposed improvements.

## Reproduction

From the repository root, install `requirements.txt`. Place the two 1A directories and `MANIFEST.sha256` in `tmp/cross/1A/`, the 1B ZIP at the root, the four COMMON pairs in `data/baseline/common_scoring/` and the 1C data in `data/advanced/ringdown/`.

```bash
python -m src.evaluator.challenge tune
python -m src.evaluator.challenge test
```

The first step verifies SHA-256, repeats the search and checks the selected parameters against the code. The test step can run independently with the supplied lock file. The scorer uses only M0–M3. CSV files include per-axis M0, both sensors and three controls. RLS + LP100 is a nominal comparison only and carries no ranking claim.
