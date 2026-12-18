# 1C · Kết quả lọc IMU trên challenge của 1A, 1B và 1C

**Bộ lọc được chọn** là `motion_fir`. Sau khi khóa tham số, bộ lọc đạt **15/15 ca kiểm thử** và **4/4 ca COMMON**. Trên 15 ca kiểm thử, M1 gyro trung bình giảm 78,6% so với RLS + LP100. Cả B1 và RLS + LP100 cũng qua điều kiện gyro trên 15 ca này. Cải thiện chính nằm ở sai số chuyển động.

| Tập | Số ca | M1 gyro B1 | M1 gyro RLS + LP100 | M1 gyro mới | M1 accel mới |
|---|---:|---:|---:|---:|---:|
| 1A · eval | 8 | 1,6586 | 1,6591 | 0,2647 | 0,0414 |
| 1B · toàn bộ ZIP | 5 | 0,5418 | 0,5409 | 0,2120 | 0,0686 |
| 1C · ringdown test | 2 | 0,3314 | 0,3307 | 0,1922 | 0,0107 |
| **Kiểm thử gộp** | **15** | **1,1094** | **1,1093** | **0,2375** | **0,0464** |
| COMMON | 4 | 0,1941 | 0,1918 | 0,1412 | 0,0089 |
| Tuning 1A + 1C | 10 | 1,3189 | 1,3320 | 0,2198 | 0,0366 |

M1 gyro tính bằng °/s, accel bằng m/s². Trung bình tính đều theo ca. Chỉ COMMON dùng để xếp hạng theo giao thức 0.2.4. Hai ca test 1C từng được dùng để kiểm tra generator trong giai đoạn trước. Trong đợt chọn thuật toán này cả 15 ca kiểm thử được giữ riêng. Ca ADV-V01 được tính trong ZIP 1B theo vị trí phân phối.

## Vì sao chọn FIR thích nghi

Mỗi trục dùng ba bộ lọc FIR nhân quả. Hệ số được thiết kế bằng bình phương tối thiểu có trọng số theo tần số, với tổng hệ số bằng 1 để giữ thành phần DC. Mục tiêu pha dự đoán trước 0,25 ms được xấp xỉ bằng các mẫu hiện tại và quá khứ. FFT chỉ dùng khi thiết kế hệ số. Bộ lọc không đọc RPM, tên ca, tham số nhiễu hay truth, nên không cần chạy RPM degraded cho phương pháp cuối.

Trên mỗi trục, lọc thông dải 2–18 Hz rồi lấy trung bình mũ của bình phương tín hiệu với hằng số thời gian 25 ms để ước lượng mức chuyển động E. Với g(T) = E / (E + T²), đầu ra là

```text
moving = mid + g(high) × (fast − mid)
output = slow + g(level) × (moving − slow)
```

Ngưỡng gyro là 0,002 và 0,35 rad/s. Ngưỡng accel là 0,02 và 3,5 m/s². Vì vậy một trục đang quay nhanh có thể bám chuyển động trong lúc trục khác vẫn lọc mạnh. Dùng cùng [bộ tham số](../artifacts/cross_test/locked.json) ở mọi ca.

## Chọn cấu hình trên 10 ca tune

Đã thử 136 cấu hình kể cả đối chứng trên t1–t4 của cả hai challenge 1A và hover, line của ringdown 1C. Ưu tiên số ca đạt điều kiện gyro, sau đó chọn M1 gyro trung bình nhỏ nhất. Đây là kết quả trong phạm vi đã thử.

| Cấu hình tiêu biểu | Đạt | M1 gyro (°/s) |
|---|---:|---:|
| B0 | 0/10 | 0,9587 |
| B1 | 10/10 | 1,3189 |
| RLS + LP100 | 10/10 | 1,3320 |
| RLS có hệ số quên, cập nhật theo khối | 10/10 | 2,3742 |
| NLMS theo RPM + LP100 | 10/10 | 1,4214 |
| Kalman vận tốc không đổi, tỷ lệ 10⁹ | 6/10 | 0,6633 |
| Chỉ dùng nhánh FIR trung gian | 10/10 | 0,3467 |
| Bỏ nhánh trung gian | 6/10 | 0,2683 |
| Bỏ dự đoán pha của nhánh trung gian và nhanh | 10/10 | 0,2379 |
| Bỏ trọng số bổ sung trên dải nhiễu của hai nhánh này | 10/10 | 0,3011 |
| **Đủ ba nhánh** | **10/10** | **0,2198** |

Xem [bảng chọn cấu hình](../artifacts/cross_test/selection.csv) và [M0–M3 từng lần thử](../artifacts/cross_test/tuning.csv). Mã `blend` ghi các tham số theo thứ tự slow, fast, level, clip, middle, high, edge, lead, boost. Các tham số cuối bị lược dùng giá trị mặc định trong mã.

## Kết quả từng ca

PASS khi gyro có M3 ≤ M3 của B1 trên chính bản ghi và M2 ≤ 3 ms khi xác định được. Dấu — biểu thị M2 không áp dụng. M2 bằng 0 nghĩa là điểm tối ưu ở biên dưới của khoảng tìm kiếm 0–20 ms, không chứng minh mọi tần số đều không trễ. M0 và các chỉ số accel chỉ để báo cáo.

### [Kiểm thử sau khi khóa · CSV đầy đủ](../artifacts/cross_test/test.csv)

| Ca | M1 gyro (°/s) | M2 (ms) | M3 (dB) | B1 M3 (dB) | Kết quả |
|---|---:|---:|---:|---:|---|
| 1A/resonance_drift/e1_lemniscate | 0,2164 | 0,000 | -18,51 | -15,58 | PASS |
| 1A/resonance_drift/e2_spin_climb | 0,1740 | 0,000 | -18,20 | -14,32 | PASS |
| 1A/resonance_drift/e3_random | 0,1831 | 0,000 | -17,34 | -14,19 | PASS |
| 1A/resonance_drift/e4_side_osc | 0,4812 | 0,000 | -20,69 | -17,74 | PASS |
| 1A/rpm_telemetry/e1_lemniscate | 0,2188 | 0,000 | -18,78 | -15,94 | PASS |
| 1A/rpm_telemetry/e2_spin_climb | 0,1759 | 0,000 | -18,40 | -14,07 | PASS |
| 1A/rpm_telemetry/e3_random | 0,1840 | 0,000 | -17,49 | -14,15 | PASS |
| 1A/rpm_telemetry/e4_side_osc | 0,4842 | 0,000 | -20,86 | -18,14 | PASS |
| 1C/ringdown/circle | 0,0794 | 2,053 | -22,67 | -9,00 | PASS |
| 1C/ringdown/demo | 0,3049 | 0,000 | -17,86 | -9,63 | PASS |
| 1B/ADV-V01/motor_mismatch | 0,0512 | 2,266 | -23,85 | -9,14 | PASS |
| 1B/adv_easy_hover | 0,0533 | — | -28,38 | -9,07 | PASS |
| 1B/adv_hard_aggressive_mix | 0,6663 | 0,000 | -14,95 | -9,83 | PASS |
| 1B/adv_medium_straight_roll | 0,2497 | 0,000 | -16,24 | -9,10 | PASS |
| 1B/adv_none_hover | 0,0397 | — | -28,31 | -8,84 | PASS |

### [COMMON · CSV đầy đủ](../artifacts/cross_test/common.csv)

| Ca | M1 gyro (°/s) | M2 (ms) | M3 (dB) | B1 M3 (dB) | Kết quả |
|---|---:|---:|---:|---:|---|
| COMMON/hover | 0,0410 | — | -28,70 | -8,75 | PASS |
| COMMON/line | 0,1456 | 0,000 | -24,42 | -9,44 | PASS |
| COMMON/circle | 0,0758 | 2,092 | -22,73 | -9,03 | PASS |
| COMMON/demo | 0,3024 | 0,000 | -17,88 | -9,66 | PASS |

### [Tuning · CSV đầy đủ](../artifacts/cross_test/tune.csv)

| Ca | M1 gyro (°/s) | M2 (ms) | M3 (dB) | B1 M3 (dB) | Kết quả |
|---|---:|---:|---:|---:|---|
| 1A/resonance_drift/t1_circle | 0,2765 | 0,000 | -19,54 | -17,24 | PASS |
| 1A/resonance_drift/t2_line_osc | 0,4730 | 0,000 | -20,41 | -17,77 | PASS |
| 1A/resonance_drift/t3_vertical_osc | 0,0759 | — | -30,69 | -14,48 | PASS |
| 1A/resonance_drift/t4_random | 0,1713 | 0,000 | -18,25 | -14,26 | PASS |
| 1A/rpm_telemetry/t1_circle | 0,2799 | 0,000 | -19,75 | -17,43 | PASS |
| 1A/rpm_telemetry/t2_line_osc | 0,4755 | 0,000 | -20,71 | -18,34 | PASS |
| 1A/rpm_telemetry/t3_vertical_osc | 0,0766 | — | -30,62 | -13,63 | PASS |
| 1A/rpm_telemetry/t4_random | 0,1723 | 0,000 | -18,44 | -14,40 | PASS |
| 1C/ringdown/hover | 0,0494 | — | -28,38 | -8,73 | PASS |
| 1C/ringdown/line | 0,1479 | 0,000 | -24,33 | -9,41 | PASS |

## Giới hạn và hướng xử lý

- **COMMON/line** là ca duy nhất có M1 gyro mới cao hơn RLS + LP100. M1 tăng từ 0,1144 lên 0,1456 °/s. M3 cũng kém hơn, từ −48,68 lên −24,42 dB, vẫn tốt hơn B1 ở −9,44 dB. RLS tận dụng được RPM chính xác để triệt họa âm trên COMMON. Nên thử bổ sung nhánh triệt họa âm có kiểm tra độ tin cậy RPM trong một vòng tuning mới.
- **1A** có sai lệch tĩnh. Ví dụ e4 của resonance_drift có M0 gyro x +0,486 °/s, gần mức +0,485 °/s ở B0. FIR giữ DC nên không loại được bias này. Có thể thử ước lượng bias trong giây hover đầu cho các mẫu sau. M1 đã trừ trung bình nên phải đọc kèm M0.
- **1B hard** có M1 cao nhất trong 15 ca kiểm thử, 0,6663 °/s. Phổ broadband 20–450 Hz và các xung ngắn chồng lấn dải M1. Đây là giả thuyết về phần sai số còn lại. Cần kiểm chứng riêng trước khi thay bộ lọc. Cấu hình cắt biên phần dư đã thử trên tune làm giảm số ca đạt trong một số trường hợp.
- Không có ca trượt điều kiện gyro ở cấu hình cuối. Độ trễ accel lớn nhất trên tập kiểm thử là 6,19 ms. Giới hạn 3 ms chỉ áp dụng cho gyro. Các hướng cải thiện trên chưa đưa vào bản đã chấm.

## Tái lập

Từ thư mục gốc, dùng môi trường Python trong `requirements.txt`. Đặt hai thư mục của 1A cùng `MANIFEST.sha256` tại `tmp/cross/1A/`, ZIP 1B ở gốc repo, bốn cặp COMMON tại `data/baseline/common_scoring/` và dữ liệu 1C tại `data/advanced/ringdown/`.

```bash
python -m src.evaluator.challenge tune
python -m src.evaluator.challenge test
```

Bước đầu kiểm tra SHA-256, chạy lại tìm kiếm và đối chiếu với tham số trong code. Có thể chạy riêng bước test với bản khóa đi kèm. Scorer dùng duy nhất M0–M3. Các CSV chứa cả M0 từng trục, hai cảm biến và ba phương pháp đối chứng. RLS + LP100 ở đây là đối chứng nominal, không dùng để công bố thứ hạng.
