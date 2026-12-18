# Chấm điểm chung cho UAV IMU

Scorer mặc định dùng giao thức **0.2.4**. Cả gyro và accelerometer đều có
M0–M3. Thứ hạng dùng M1 gyro trung bình trên toàn bộ các ca COMMON trong
thư mục dữ liệu. [Scorer tham chiếu của Team-01](https://github.com/dkvippro2k5/uav-imu/blob/a46a835749869c96b4e7025134837f71d8a28acd/src/evaluator/score.py)

| Metric | Cách tính |
| --- | --- |
| M0 | Bias có dấu theo từng trục sau khi cắt 0,5 giây ở mỗi đầu |
| M1 | Lấy sai số đã lọc LP80 trên toàn bản ghi, cắt hai đầu, trừ trung bình từng trục rồi tính RMS gộp ba trục |
| M2 | Dịch truth đã lọc LP80 từ 0 đến 20 ms để tìm RMS nhỏ nhất với đầu ra đã lọc LP80, rồi nội suy parabol quanh độ trễ tốt nhất |
| M3 | Tỷ số công suất Welch của đầu ra và đầu vào trong dải 100 Hz đến `min(1000, 0.9 × fs/2)`, gộp ba trục, tính bằng dB |

LP80 là Butterworth bậc 4 tại 80 Hz, chạy zero-phase trong scorer. M0 và M1
gyro được báo cáo theo °/s, accelerometer theo m/s². Mỗi ca tính lại B1,
là Butterworth nhân quả bậc 2 với cutoff gyro 100 Hz và accelerometer 50 Hz.
Một phương pháp được xếp hạng khi gyro đạt **M2 ≤ 3 ms** (khi xác định được) và
**M3 ≤ M3 của B1** ở mọi ca COMMON. Phương pháp có M1 gyro trung bình nhỏ
hơn xếp trước.

## Tạo và chấm submission

Chuẩn bị các cặp `<ca>_input.npz` và `<ca>_truth.npz`. Để tái lập bảng
tham chiếu, sinh bốn quỹ đạo `hover`, `line`, `circle`, `demo` bằng seed
mặc định của generator COMMON tại commit đã ghim. Dùng thư mục riêng cho
bốn ca này để bảng xếp hạng dùng đúng bộ dữ liệu. [Cách chạy generator](usage.md#data-generation)

Ví dụ chạy từ thư mục gốc của repo sau khi đặt bốn cặp vào
`data/baseline/common_scoring`. Giá trị `DSP_261` là nhãn nhóm trong ví dụ.

```bash
python -m src.algorithm.submit --method project \
  --team DSP_261 --data data/baseline/common_scoring --out tmp/submissions/project
python -m src.algorithm.submit --method b1 --method-name B1 \
  --team DSP_261 --data data/baseline/common_scoring --out tmp/submissions/B1
python -m src.algorithm.submit --method b0 --method-name B0 \
  --team DSP_261 --data data/baseline/common_scoring --out tmp/submissions/B0
python -m src.evaluator.score --data data/baseline/common_scoring \
  --submission tmp/submissions/project --submission tmp/submissions/B1 \
  --submission tmp/submissions/B0 \
  --out tmp/common_scores.csv
```

Dùng `--method b0` để tạo mốc tín hiệu đo gốc. Runner `project` lấy bộ lọc
từ `configs/project.yaml` và đọc dữ liệu input. Scorer đọc truth. Mỗi
submission lưu `gyro_filt`, `acc_filt` với shape `(N,3)` theo đúng thứ tự
mẫu, cùng `meta` gồm `team`, `method_name`, `uses_rpm`,
`interface_version`. Kết quả COMMON nằm trong `<ca>.npz`. Dữ liệu có
`meta.case` dùng `<case>/<ca>.npz` và được báo cáo theo từng ca.

CSV có hai dòng mỗi ca và dòng `BASELINE_AVERAGE` cho mỗi submission chứa
ca COMMON. Cột `B1_M3_db` ghi ngưỡng M3 của ca đó. Ca có file thiếu hay
sai định dạng được ghi lý do và trạng thái `not scored`.
Xem [CSV đã chấm trên bốn ca COMMON](../artifacts/imu_shared_scores.csv).

## Quy tắc 0.2.4

Scorer chấp nhận cả file 0.2.3 và áp dụng quy tắc 0.2.4. Dùng
`--interface-version 0.2.3` ở cả hai lệnh để tái lập cách chấm cũ. M2 để trống
khi RMS chuyển động thật sau LP80, cắt biên và trừ trung bình nhỏ hơn
0,5 °/s cho gyro hoặc 0,02 m/s² cho accelerometer. Ca đó dùng M3 khi
xét điều kiện xếp hạng gyro.

Với bộ lọc dùng RPM, chạy thêm cùng lệnh submit với `--degraded-rpm`,
cùng `--team` và `--method-name`, và một thư mục `--out` riêng. Runner
áp dụng trễ 2 ms và nhiễu nhân Gaussian 1% với seed 0 lên tốc độ motor.
Truyền cả hai thư mục vào scorer với hai cờ `--submission`. Dòng có
`rpm_mode=degraded` ghi kết quả độ bền và để trống cột `rank`. Dùng
`--degraded-submission` để chỉ định thư mục kết quả RPM suy giảm do công cụ
khác xuất. Nếu thiếu bản degraded, scorer báo lỗi báo cáo và trả mã 1.
Thứ hạng nominal vẫn chỉ phụ thuộc vào M1 và hai điều kiện M2, M3.

## Kết quả và hình minh họa

Bản nộp của 1C dùng [FIR thích nghi](../src/algorithm/README.md) cho cả hai cảm biến.
Bộ lọc này khai báo `uses_rpm=false`, do đó chỉ chạy bản nominal.
Chỉ điều chỉnh tham số trên dữ liệu nhóm có `group=tune`,
rồi giữ nguyên cho mọi ca. Scorer loại các ca có `meta.case` hoặc
`meta.group` khỏi trung bình COMMON. Nếu dữ liệu ngoài chỉ có `fs`,
hãy chạy riêng và dùng tùy chọn `--team-data` để bỏ xếp hạng.

Cài `requirements-demo.txt` và tạo hình theo từng ca bằng lệnh

```bash
python -m src.evaluator.figures --data data/baseline/common_scoring \
  --submission tmp/submissions/project --out artifacts/shared
```

Xem [line](../artifacts/shared/line.png), [circle](../artifacts/shared/circle.png),
[demo](../artifacts/shared/demo.png) và [hover](../artifacts/shared/hover.png).
Vùng xanh trên đồ thị M2–M3 biểu thị điều kiện đạt. Khi kiểm thử chéo,
giữ nguyên bộ lọc, gửi kèm hình và CSV, ghi đạt/trượt theo từng ca,
nguyên nhân và hướng khắc phục nếu trượt.
