# UAV IMU filter benchmark

**Selected filter** is motor-harmonic RLS with ridge 0.1 followed by a causal
second-order Butterworth low-pass at 40 Hz. This configuration scored
**+35.03 dB** mean SNR improvement over the measured data on held-out
maneuvers with **7.0 ms** p95 absolute signal lag.

## Comparison

| Filter | Development ΔSNR (dB) | Development p95 lag (ms) | Holdout ΔSNR (dB) | Holdout p95 lag (ms) |
| --- | ---: | ---: | ---: | ---: |
| Raw IMU | 0.00 | 2.0 | 0.00 | 1.5 |
| Low-pass 40 Hz | 24.60 | 7.5 | 22.60 | 7.0 |
| Motor notch, 16 Hz bandwidth, then low-pass 40 Hz | 41.78 | 8.0 | 34.30 | 7.5 |
| RLS, ridge 0.1, then low-pass 40 Hz | **42.02** | **7.5** | **35.03** | **7.0** |

- The selected filter improved held-out maneuver SNR by **25.97 dB** on the
  gyro axes and **44.09 dB** on the accelerometer axes. Its first-second
  average improvement on the holdout was **24.73 dB**.
- Across the three hover seeds, the selected filter attenuated each 150, 300,
  and 450 Hz band by at least **64.9 dB** across all six axes. The largest
  absolute mean vertical accelerometer error after the first second was
  **0.00053 m/s²**.
- Single-sample timing on an Intel Core i5-10400 sustained approximately
  **6,368 samples/s**, with **0.20 ms** p95 computation time per sample.
  Signal lag and CPU computation time are measured independently.

The estimated lag on the raw reference reflects alignment uncertainty from noise.

## Protocol

The benchmark screened 35 configurations on nine development recordings from
`hover`, `line`, and `circle`. It selected settings under a 10 ms p95
signal-lag limit and a 2,000 samples/s throughput floor. Settings were frozen
before scoring the six `demo` and `csv_path` holdout recordings. SNR values in
the table average the six channel improvements over maneuver intervals and then
over recordings with maneuvers.

The inputs were generated with UAV-IMU-COMMON v1.0.0
at revision `c47059396fa5ee0e4bf9a5efe253c481f34eb195`. Results describe
this simulator with exact rotor telemetry. The development grid, per-axis
RMSE and ΔSNR, segment lags, and hover checks are in the [benchmark JSON](../artifacts/imu_benchmark.json).
Follow the [usage guide](../docs/usage.md) to reproduce the run.
