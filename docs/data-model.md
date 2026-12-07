# UAV IMU data model

## Baseline

UAV-IMU-COMMON simulates a quadrotor following a YAML trajectory and samples
body-frame angular rate and specific force at 2 kHz. The measured signal is the
sum of the simulated clean signal, motor vibration and Gaussian white sensor
noise. Motor vibration follows the first three harmonics of the four rotor
speeds. Its amplitude varies with the square of each rotor speed and its initial
phase is drawn once per motor, harmonic, and channel for each recording.
[Upstream data model](https://github.com/tktran05/UAV-IMU-COMMON/blob/c47059396fa5ee0e4bf9a5efe253c481f34eb195/docs/data-model.md)

## Harmonic reference for filtering

For sample `n`, integrate rotor `m`'s angular speed as
`phase[m, n] = sum(omega[m, 0:n+1]) / fs`. For harmonic order `k`, use
`h[k] * (omega[m, n] / omega_hover)^2` times the sine and cosine of
`k * phase[m, n]`. The two fitted coefficients absorb the unknown initial
phase and channel gain. Regularized RLS estimates each channel's coefficients
from current and earlier measurements. The output subtracts the vibration
prediction formed with the preceding weights.
[Generator implementation](https://github.com/tktran05/UAV-IMU-COMMON/blob/c47059396fa5ee0e4bf9a5efe253c481f34eb195/src/data_generator/imu.py)

The benchmark models exact synchronized rotor speeds, a rigid airframe,
stationary harmonic coefficients within each recording, and white sensor noise.
These conditions describe the scope of the measured performance in the
[benchmark report](../reports/imu_benchmark.md).
