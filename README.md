# DSP 261 · Nhóm 1C · Lọc rung IMU trên UAV

[English](README-en.md) · [Web tiếng Anh](index-en.html)

Nhóm mô phỏng rung khung UAV và dao động tắt dần, sau đó dùng ba bộ lọc FIR nhân quả để ước lượng chuyển động trên từng trục. Thuật toán mặc định `motion_fir` không cần tốc độ motor.

- [Data Generator · Frame và Ringdown](src/data_generator/README.md)
- [Algorithm · FIR thích nghi ba nhánh](src/algorithm/README.md)
- [Bảng điểm M0–M3 của 29 ca kiểm thử](artifacts/cross_test/cross_test_1C_29.csv)
- [Giao thức đánh giá 0.2.4](docs/shared-evaluation.md)

## Website và GitHub Pages

Mở [index.html](index.html) trong trình duyệt để xem offline cùng thư mục `web/`. Trang dùng số liệu đã tính sẵn, không cần máy chủ Python. Địa chỉ dự kiến sau khi triển khai là [quaquytngot.github.io/DSP_261/](https://quaquytngot.github.io/DSP_261/).

Trong **Settings → Pages → Build and deployment → Source**, chọn **GitHub Actions** một lần. [Workflow Pages](.github/workflows/pages.yml) chạy khi push vào `main`. Để chạy lại, vào **Actions → Deploy DSP Lab to GitHub Pages → Run workflow** và chọn `main`. Xem URL đã triển khai ở job `deploy`.

Pages chỉ nhận `index.html`, `index-en.html`, CSS, JavaScript, dữ liệu hiển thị và hình UAV. Từ gốc repo, chạy `python -m src.evaluator.web_results` để tái tạo `web/scores.js` và các đồ thị trong `web/signals/`. Cần dữ liệu và manifest 1A ở `tmp/cross/1A/`, `adv.zip`, COMMON, Frame và Ringdown. Script kiểm tra cấu hình đã khóa và điểm CSV, chấm RLS với RPM gốc rồi xuất cửa sổ một giây và PSD toàn bản ghi. Nếu repo công khai, mọi file commit vẫn đọc được trên GitHub, kể cả các file không triển khai lên Pages. Giữ riêng các bản ghi NPZ, ZIP trao đổi và thông tin xác thực.

## Getting started

1. Follow [the usage guide](docs/usage.md) to generate a dataset, filter it, and score the result.
2. Read [the interface](docs/interface.md) for the NPZ fields, units, and input/output contract.
3. Review the [benchmark protocol and runtime defaults](configs/project.yaml).
4. See the [historical benchmark](reports/imu_benchmark.md) for the earlier methods.
5. Open the [IMU demo](docs/demo.md) to compare filter versions and export figures.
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
