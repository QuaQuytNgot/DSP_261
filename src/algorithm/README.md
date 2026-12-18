# Nhóm 1C · Lọc IMU bằng FIR thích nghi ba nhánh

Khi UAV bay treo, một bộ lọc làm mượt mạnh giúp giảm rung. Khi UAV đổi hướng, chính bộ lọc đó có thể làm chậm tín hiệu điều khiển. **Motion FIR** ước lượng mức chuyển động riêng cho từng trục và trộn ba đáp ứng lọc theo mức đó. Một trục có thể bám nhanh trong khi hai trục kia vẫn được làm mượt.

## Dữ liệu và đường đi của tín hiệu

Đọc `gyro_meas` (rad/s), `acc_meas` (m/s²) và `meta.fs` từ file input theo [giao diện COMMON](../../docs/interface.md). Mỗi hàng có sáu giá trị, lần lượt là ba trục gyro rồi ba trục accel. Giữ nguyên số mẫu, thứ tự trục và đơn vị.

Bộ lọc RLS trước đây dùng tốc độ motor để dự đoán họa âm. Khi RPM trễ hoặc mất mẫu, pha dự đoán có thể lệch. Bản `motion_fir` chỉ xử lý sáu kênh IMU. Trường `motor_speed` vẫn có trong file chung, nhưng không tham gia tính toán. Vì vậy submission khai báo `uses_rpm=false`. Truth chỉ dùng trong bước chấm.

```text
                     ┌── FIR chậm ────┐
Mẫu IMU từng trục ───┼── FIR giữa ────┼── Trộn theo E ── Đầu ra
                     ├── FIR nhanh ───┘        ↑
                     └── Lọc 2–18 Hz → Bình phương → Làm mượt E
```

## 1. Ba bộ lọc nhân quả

Ở mỗi nhánh, đầu ra là tổng có trọng số của mẫu hiện tại và các mẫu trước.

$$
y_i[n]=\sum_{k=0}^{N_i-1}h_i[k]x[n-k],\qquad \sum_k h_i[k]=1.
$$

Tổng hệ số bằng 1 giúp giữ giá trị không đổi, ví dụ thành phần trọng lực khi bay treo. Lúc khởi động, dùng mẫu đầu để khởi tạo lịch sử. Chiều dài cửa sổ là lượng lịch sử được dùng, không phải độ trễ M2.

| Nhánh | Lịch sử | Số hệ số ở 2 kHz | c (Hz) | p | f₀ (Hz) | P | B |
|---|---:|---:|---:|---:|---:|---:|---:|
| Chậm | 200 ms | 401 | 6 | 6 | 48 | 10 | 50 |
| Giữa | 150 ms | 301 | 16 | 7 | 30 | 4 | 40 |
| Nhanh | 150 ms | 301 | 25 | 7 | 30 | 4 | 40 |

[Hàm thiết kế](predictive.py) chọn hệ số bằng bình phương tối thiểu có trọng số. Với đáp ứng tần số $H(f)$, hàm mục tiêu của từng nhánh là

$$
\sum_f W_m(f)|H(f)-e^{j2\pi f\delta}|^2+W_n(f)|H(f)|^2,
\qquad \delta=0.00025\ \mathrm{s}.
$$

Trong đó $W_m=(c/\max(f,1.5))^p$ ưu tiên bảo toàn chuyển động thấp tần. Dưới $f_0$, $W_n=1$. Từ $f_0$ trở lên, $W_n=1+P+B/(1+(f/85)^8)^2$ để hạn chế truyền nhiễu. Các giá trị c là tham số trọng số, không phải tần số cắt −3 dB.

FFT ngược biến các trọng số phổ thành hệ phương trình Toeplitz khi khởi tạo. Mục tiêu pha bù trước 0,25 ms được xấp xỉ bằng các hệ số nhân quả. Bộ lọc không đọc mẫu tương lai. Khi chạy, mỗi trục cần ba phép tích chập và một số phép cập nhật trạng thái trên mỗi mẫu.

## 2. Ước lượng chuyển động và trộn

Gọi $b[n]$ là đầu ra bộ lọc Butterworth thông dải 2–18 Hz, thiết kế với `butter(3, ..., output="sos")`. Từ $E[-1]=0$, cập nhật

$$
\alpha=1-e^{-1/(0.025f_s)},\qquad
E[n]=(1-\alpha)E[n-1]+\alpha b[n]^2.
$$

Với $g(T)=E/(E+T^2)$, đầu ra được tính theo hai bước.

$$
v=y_{mid}+g(T_2)(y_{fast}-y_{mid}),\qquad
y=y_{slow}+g(T_1)(v-y_{slow}).
$$

| Cảm biến | T₁ | T₂ |
|---|---:|---:|
| Gyro | 0,002 rad/s | 0,35 rad/s |
| Gia tốc kế | 0,02 m/s² | 3,5 m/s² |

Khi $E=T_1^2$, nhánh chậm đóng góp 50%. Khi $E$ lớn hơn nhiều so với $T_2^2$, đầu ra tiến gần nhánh nhanh. Các ngưỡng cố định cho mọi ca. Đồ thị trên [web thực nghiệm](../../index.html#filter) cho phép thay đổi mức chuyển động để quan sát trọng số.

## 3. Chạy và kiểm tra

Dùng Python ≥ 3.10 tại thư mục gốc. Chuẩn bị dữ liệu theo [hướng dẫn generator](../data_generator/README.md).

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

Dùng `filter` để lưu kết quả cục bộ và `submit` để tạo file chấm chung gồm `gyro_filt`, `acc_filt` và metadata 0.2.4. Với luồng trực tiếp, giữ nguyên đối tượng `CausalImuFilter` giữa các khối, khởi tạo lại khi đổi bản ghi. [Kiểm thử](../../tests/test_motion_fir.py) kiểm tra xử lý từng mẫu, thay đổi dữ liệu tương lai, RPM bằng 0 và tín hiệu hằng.

## 4. Lựa chọn và giới hạn

Trong 136 cấu hình gồm cả đối chứng, nhóm ưu tiên số ca đạt M2, M3 rồi tối thiểu hóa M1 gyro trung bình trên 10 ca tuning. Cấu hình [đã khóa](../../artifacts/cross_test/locked.json) đạt 10/10, M1 bằng 0,2198 °/s. Bỏ nhánh giữa chỉ còn 6/10 ca đạt.

Trên 15 ca kiểm thử, M1 gyro trung bình là 0,2375 °/s so với 1,1093 °/s của RLS + LP100. Cả hai đều đạt 15/15. Trên COMMON, FIR đạt 4/4 với M1 trung bình 0,1412 °/s. Riêng ca bay thẳng, RLS cho M1 thấp hơn. FIR giữ cả bias tĩnh và có thể nhầm rung thấp tần với chuyển động. Kết quả mô phỏng chưa xác nhận độ trễ tính toán trên phần cứng bay.

Xem [báo cáo từng ca](../../reports/cross_test.md) và [quy tắc M0–M3](../../docs/shared-evaluation.md).
