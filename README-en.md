# DSP 261 · Team 1C · UAV IMU vibration filtering

We simulate frame vibration and sensor mount ringdown, then estimate motion on each axis with three causal FIR filters. Our default method, `motion_fir`, works without motor speed.

- [Data generator · Frame and Ringdown](src/data_generator/README-en.md)
- [Algorithm · Adaptive three-branch FIR](src/algorithm/README-en.md)
- [M0–M3 scores for all 29 test flights](artifacts/cross_test/cross_test_1C_29.csv)
- [Shared evaluation protocol 0.2.4](docs/shared-evaluation-en.md)

## Website and GitHub Pages

Open [index-en.html](index-en.html) or [index.html](index.html) alongside the `web/` folder. Both work offline using precomputed data. Use the language switch to change languages. The expected deployed URL is [quaquytngot.github.io/DSP_261/](https://quaquytngot.github.io/DSP_261/).

Choose **GitHub Actions** under **Settings → Pages → Build and deployment → Source** once. The [Pages workflow](.github/workflows/pages.yml) runs on pushes to `main`. To rerun it, choose **Actions → Deploy DSP Lab to GitHub Pages → Run workflow** and select `main`. The deploy job displays the published URL.

Pages receives both HTML files, styles, scripts, visualization data and the UAV illustration. Run `python -m src.evaluator.web_results` from the repo root to regenerate `web/scores.js` and the per-flight signals in `web/signals/`. This requires the 1A recordings and manifest in `tmp/cross/1A/`, local `adv.zip`, COMMON, Frame and Ringdown. The script checks the locked configuration and CSV scores, computes nominal RLS and exports one-second windows and full-record PSDs. All commits in a public repository are accessible on GitHub even if Pages omits those files. Keep NPZ recordings, shared ZIP archives and credentials private.

## Getting started

1. Follow [the usage guide](docs/usage.md) to generate a dataset, filter it, and score the result.
2. Read [the interface](docs/interface.md) for the NPZ fields, units, and input/output contract.
3. Review the [benchmark protocol and runtime defaults](configs/project.yaml).
4. See the [historical benchmark](reports/imu_benchmark.md) for the earlier methods.
5. Open the [IMU demo](docs/demo-en.md) to compare filter versions and export figures.
6. Fill in [GROUP_INFO.md](GROUP_INFO.md) and keep work logs under `logs/work/`.

## Repository structure

```text
.
├── GROUP_INFO.md                 # Team and topic information
├── AI_USAGE.md                   # AI usage declaration
├── README.md
├── configs/                      # Run configuration and interface version
├── docs/                         # Model, interface, and usage documentation
├── src/
│   ├── data_generator/           # Baseline and advanced data generators
│   ├── algorithm/                # Baseline and advanced algorithms
│   └── evaluator/                # Metrics, evaluator, and validator
├── data/
│   ├── baseline/                 # Public baseline data
│   ├── advanced/                 # Team-generated advanced data
│   └── tests/                    # Test data and test cases
├── reports/                      # Technical report and appendices
├── slides/                       # Presentation slides
├── logs/
│   ├── meetings/                 # Meeting minutes
│   └── work/                     # Work logs
└── artifacts/                    # Run results, plots, demos, and evidence
```

## Challenge data for other teams

Challenge datasets must be uploaded to the shared [Google Drive folder](https://drive.google.com/drive/folders/1ITuDtuFODzus5bAaQVihR5sXhCHIapS5?usp=sharing).

Inside that shared folder, use the following structure:

```text
Projects/
└── Project-1/
    ├── Team-01/
    ├── Team-02/
    ├── Team-03/
    └── ...
```

Each team must:

1. Create one folder named `Team-xx` inside `Projects/Project-1/`.
2. Upload its challenge datasets into that team folder.
3. Keep the folder name consistent with the team ID in `GROUP_INFO.md`.
4. Include a short `README.md` or `manifest` describing each dataset, its configuration, its expected format, and the reason why the simulated cases are realistic.
5. Do not upload passwords, tokens, personal data, or unrelated files.

The repository should contain the generator and documentation for the challenge data; the shared Drive folder stores the data files used to challenge the other teams.

## Important rules

- Do not commit passwords, tokens, personal data, or local environment files.
- Every important simulated dataset must have a description and justification in the documentation.
- Commits do not replace work logs. Logs should record what was tried, what happened, and what decisions were made.
- Every component must include instructions for reproducing its results.
- Ask the instructor before using Git LFS or external storage for large files.

## Minimum run commands

```bash
python -m pip install -r requirements.txt

OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m src.evaluator.benchmark \
  --generator-root ../UAV-IMU-COMMON \
  --data-dir data/baseline/generated --output artifacts/imu_benchmark.json

python -m src.algorithm.filter --input data/baseline/generated/demo_s101_input.npz

python -m src.evaluator.evaluate \
  --input data/baseline/generated/demo_s101_input.npz \
  --truth data/baseline/generated/demo_s101_truth.npz \
  --filtered data/baseline/generated/demo_s101_filtered.npz
```

The benchmark takes a local copy of [UAV-IMU-COMMON](https://github.com/tktran05/UAV-IMU-COMMON)
at the revision in [the usage guide](docs/usage.md).
