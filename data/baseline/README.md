# Baseline data

The baseline comes from the pinned UAV-IMU-COMMON v1.0.0 generator. The
[usage guide](../../docs/usage.md) shows how to generate one recording or the
full benchmark suite. The [project configuration](../../configs/project.yaml)
lists the trajectories, seeds, and generator revision needed to reproduce it.

The benchmark stores regenerable `*_input.npz` and `*_truth.npz` in
`generated/`. `hover` checks stationary rotor harmonics and gravity,
`line` and `circle` exercise translation and turning, and `demo` and
`csv_path` exercise mixed maneuvers and an imported path on the holdout set.
