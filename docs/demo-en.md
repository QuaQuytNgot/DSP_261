# IMU filter comparison demo

## Run the demo

From the root of `DSP_261`, install the demo dependencies and start the server.

```bash
python -m pip install -r requirements-demo.txt
python -m src.demo.server
```

Open [the English viewer](http://127.0.0.1:8051/index-en.html). The viewer reads recordings from `data/baseline/generated/`. Use `--data-dir path/to/data` to change the folder. Each recording needs `<case>_input.npz`. Put `<case>_truth.npz` beside it for ground truth and error metrics. See [data generation](usage.md#data-generation).

## Inspect and export plots

- Choose a recording, filters A and B, a sensor and an axis. Zoom with Plotly and toggle traces via the legend.
- Select a flight segment, the first second or the whole recording. Set **From** and **To** for a custom window. RMSE and ΔSNR use every sample in the applied window with ground truth at the original timestamps.
- Select **Residual** for the Welch spectrum of errors relative to ground truth or **Signal** for the signals’ power spectral densities. Blue bands show each harmonic’s frequency range across all four motors in the selected window.
- Choose **Download PNG** to export a chart with the current zoom and visible traces.

Examples use Z acceleration from `demo_s101` over 1.801–4.8005 seconds, comparing RLS + 40 Hz low-pass with dynamic notch + 40 Hz low-pass. [Time series](../artifacts/demo/demo_s101_acc_z_time.png) · [Welch residual spectrum](../artifacts/demo/demo_s101_acc_z_residual_psd.png)

## Add, edit or remove a filter

The A/B menus use `profiles` from [configs/demo.yaml](../configs/demo.yaml). Add one entry per filter and click **Reload configuration**. Give variants different keys to compare them.

Two example entries under `profiles` follow.

```yaml
  rls-80:
    label: "RLS + LP 80 Hz"
    filter: {method: rls, ridge: 0.1, cutoff_hz: 80}
  rls-v2:
    label: "RLS v2 experiment"
    output_dir: ../data/baseline/generated/variants/rls-v2
```

The `filter` field accepts [filter CLI](../src/algorithm/filter.py) parameters. The option `project_default: true` uses [configs/project.yaml](../configs/project.yaml). To preserve causal state, the demo filters from the start of the recording before selecting the viewing window.

For a new algorithm, set `output_dir` to the folder containing each `<case>_filtered.npz`, relative to the YAML directory. For example, create `data/baseline/generated/variants/rls-v2/demo_s101_filtered.npz` for `rls-v2` on `demo_s101`. Include `t`, `gyro_filtered` and `acc_filtered` according to the [filter interface](interface.md#filter-output). Timestamps must match the input. Edit the YAML entry to change its label or parameters, or delete it to remove the profile.
