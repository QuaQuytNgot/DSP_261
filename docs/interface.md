# UAV IMU filter interface

The filter estimates clean angular rate and specific force sample by sample. Each
estimate uses the current measurement, current rotor speeds, and state from
earlier samples. The accelerometer output preserves the gravity component in
the body frame.

## Generator input and reference

`<name>_input.npz` uses the UAV-IMU-COMMON v1.0.0 schema. Arrays use
`float64` with an equal sample count `N`.

| Key | Shape | Unit | Meaning |
| --- | --- | --- | --- |
| `t` | `(N,)` | s | Uniform timeline starting at zero with a 0.5 ms step |
| `gyro_meas` | `(N, 3)` | rad/s | Measured angular rate in body FLU order |
| `acc_meas` | `(N, 3)` | m/s² | Measured specific force in body FLU order |
| `motor_speed` | `(N, 4)` | rad/s | Rotor speeds ordered front-left, front-right, rear-right, rear-left |
| `meta` | JSON string scalar | | Sampling rate, version, seed, trajectory, and common model parameters |

FLU means forward, left, up. The filter gets the sampling rate from `meta.fs`
and the RLS carrier weights and hover rotor speed from `meta.common`.
The evaluator reads `<name>_truth.npz` and pairs it with the input by timestamps,
generator version, common parameters, trajectory, and seed. It uses
`gyro_true`, `acc_true`, `seg_id`, and `seg_names` to score the estimates and
identify maneuver intervals.

The upstream schema defines both generator files in detail.
[UAV-IMU-COMMON interface](https://github.com/tktran05/UAV-IMU-COMMON/blob/c47059396fa5ee0e4bf9a5efe253c481f34eb195/docs/interface.md)

## Filter output

The default output path is `<name>_filtered.npz` beside the input. Each output
row has the same timestamp, axis order, and units as its input row.

| Key | Shape | Unit |
| --- | --- | --- |
| `t` | `(N,)` | s |
| `gyro_filtered` | `(N, 3)` | rad/s |
| `acc_filtered` | `(N, 3)` | m/s² |

## Entry points

```bash
python -m src.algorithm.filter --input line_s5_input.npz
python -m src.evaluator.evaluate \
  --input line_s5_input.npz --truth line_s5_truth.npz --filtered line_s5_filtered.npz
```

The Python entry point `CausalImuFilter.process(values, motor_speed)` consumes
successive `float64` blocks of `(N, 6)` IMU values and `(N, 4)` rotor speeds. Concatenate the three
gyro axes before the three accelerometer axes. Create a new filter instance at
the start of each recording. See [usage](usage.md) for configuration and
benchmark commands.
