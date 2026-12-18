# Nhóm 1C · Data Generator nâng cấp · Rung khung theo tải và dao động tắt dần trên UAV

**Phiên bản 2 · UAV-IMU-COMMON 1.0.0 · Giao thức chấm 0.2.4**

Sau một kích thích ngắn, giá đỡ IMU có thể tiếp tục dao động rồi dần ổn định. Bộ lọc có phân biệt được dao động này với chuyển động cần giữ lại khi cả hai cùng xuất hiện dưới 80 Hz?

- `frame` là mức nhẹ, thêm rung khung 110–130 Hz theo tải motor.
- `ringdown` là mức mặc định, giữ nguyên rung của `frame` và thêm các đợt dao động tắt dần 68–86 Hz. Một phần năng lượng đi vào dải đo M1. Hạ cutoff để chặn rung có thể làm tăng độ trễ M2.

## 1. Phạm vi

COMMON mô phỏng quỹ đạo và động lực học UAV, sinh tín hiệu IMU sạch, rung theo ba họa âm motor và nhiễu trắng. Generator của nhóm đọc bốn cặp COMMON rồi bổ sung rung vào gyro và accelerometer. Giữ nguyên quỹ đạo, tín hiệu sạch, RPM, nhiễu trắng, tần số lấy mẫu và giây đầu để hiệu chuẩn.

Mô hình giả lập một vùng cộng hưởng của khung chịu kích thích ngẫu nhiên. Tần số trung tâm cố định, biên độ biến đổi theo tải motor. Một đợt kích thích ngắn giữa chuyến bay giúp quan sát bộ lọc khi độ rung thay đổi ngay cả lúc hover. Dải tần và cường độ là tham số thử nghiệm, chưa được đo trên UAV thật. Mô hình chỉ tác động lên phép đo IMU, không phản hồi vào động lực học.

| Thư mục | Bản ghi | Seed COMMON | Mục đích |
|---|---|---:|---|
| tune | hover | 1 | Quan sát rung khi UAV đứng yên |
| tune | line | 2 | Kiểm tra khi tăng tốc và giảm tốc |
| test | circle | 3 | Kiểm tra khi bay vòng liên tục |
| test | demo | 42 | Kiểm tra khi thay đổi nhiều chế độ bay |

Chỉ chỉnh tham số trên `tune`. Dùng cùng một cấu hình cho mọi ca. Cả bốn ca đều là dữ liệu nâng cấp, tách khỏi bảng xếp hạng COMMON.

### Từ bản ghi COMMON đến bộ thử thách

```text
COMMON input + truth ── kiểm tra thời gian, metadata và thành phần tín hiệu
           │
           ├── Tốc độ motor → tải tương đối → rung khung r
           ├── Seed riêng → các đợt dao động tắt dần q
           │
           └── Cộng r (frame) hoặc r + q (ringdown) vào phép đo và rung
                     ├── input → bộ lọc
                     └── truth → bộ chấm
```

Generator của nhóm (`src/data_generator/generate.py`) cần đủ bốn cặp gốc, mỗi ca dài ít nhất 4 giây và có tần số lấy mẫu trên 260 Hz để dải 110–130 Hz nằm dưới Nyquist. Mỗi lần sinh xuất tám file NPZ và một README ghi profile cùng seed. Chương trình chỉ chuyển thư mục tạm sang đích khi hoàn tất cả bốn ca.

## 2. Công thức

### Rung khung theo tải

Với từng cảm biến, sinh ba chuỗi Gaussian chuẩn độc lập và lọc qua Butterworth thông dải 110–130 Hz để được $z[n]$. Lệnh thiết kế là `butter(3, [110, 130], btype="bandpass", fs=fs, output="sos")`, sau đó dùng `sosfilt`. Đọc $f_s$ từ `meta.fs`.

Gọi $t$ là thời gian tính bằng giây, $T$ là thời điểm mẫu cuối, $S(x)=\sin^2(\pi\,\mathrm{clip}(x,0,1))$. Với $\omega_h$ là tốc độ góc motor khi hover, tính

$$
L[n]=\frac{1}{4}\sum_{m=1}^{4}\left(\frac{\omega_m[n]}{\omega_h}\right)^2
$$

$$
A(t)=\sin^2\left(\frac{\pi}{2}\,\mathrm{clip}\left(\frac{t-1}{0.5},0,1\right)\right),
\quad
u[n]=z[n] L[n] A(t)\left[1+S\left(\frac{t/T-0.4}{0.2}\right)\right].
$$

- $L$ xấp xỉ tải tương đối từ bình phương tốc độ bốn motor.
- $A$ giữ nguyên giây đầu rồi tăng êm từ 0 lên 1 trong 0,5 giây.
- Từ 40% đến 60% thời lượng, hệ số kích thích tăng từ 1 lên 2 rồi trở về 1. Ví dụ, với hover dài 20 giây, đợt rung kéo dài từ giây 8 đến 12.

Gọi $v$ là rung motor gốc. Chuẩn hóa trên toàn bản ghi, gộp ba trục và tính riêng từng cảm biến.

$$
r=0.06\,\mathrm{RMS}(v)\frac{u}{\mathrm{RMS}(u)},\qquad
v_{new}=v+r,\qquad y_{new}=x_{true}+v_{new}+e_{white}.
$$

Mức 6% áp dụng cho RMS của thành phần thêm vào, không phải mức tăng RMS tổng. Việc chuẩn hóa dùng toàn bản ghi chỉ diễn ra khi sinh dữ liệu.

### Dao động tắt dần

Cứ 1,5 giây kể từ giây thứ nhất, chọn thời điểm kích thích lệch ngẫu nhiên 0,05–0,40 giây so với đầu khoảng. Chỉ dùng các khoảng bắt đầu trước $T-1$. Mỗi đợt có tần số $f_j$ chọn đều trong 68–86 Hz và hằng số thời gian $\tau_j$ chọn đều trong 70–140 ms. Với $s=t-t_j$,

$$
d_j(t)=a_j e^{-s/\tau_j}\sin(2\pi f_j s),\qquad 0\le s<7\tau_j.
$$

Ngoài khoảng này, $d_j=0$. Gyro và accel dùng chung thời điểm, tần số và tốc độ suy giảm. Mỗi cảm biến có hướng tác động $a_j$ riêng lấy từ ba số Gaussian chuẩn rồi chuẩn hóa về độ dài 1. Đây là giả định mô phỏng nhiều đợt kích thích với đáp ứng khác nhau.

Cộng các đợt thành $d=\sum_j d_j$. Tín hiệu bổ sung và rung cuối cùng cho mỗi cảm biến là

$$
q=0.018\,\mathrm{RMS}(v)\frac{d}{\mathrm{RMS}(d)},\qquad v_{new}=v+r+q.
$$

Mức 1,8% là tỷ lệ RMS trên cả bản ghi. Biên độ tức thời có thể cao hơn vì năng lượng tập trung trong các đợt ngắn. Chỉ thay đổi `*_vib` và `*_meas` trong các mảng tín hiệu. Giữ nguyên nhiễu trắng và dữ liệu chuyển động.

## 3. Cách tạo lại

Cài Python ≥ 3.10 và `python -m pip install -r requirements.txt` trong repo DSP_261. Nếu đã có bốn cặp gốc trong `data/baseline/common_scoring/`, chạy trực tiếp lệnh dưới đây từ thư mục gốc. Mỗi lần chạy dùng thư mục đích mới để tránh ghi đè.

```bash
python -m src.data_generator.generate --source data/baseline/common_scoring \
  --profile ringdown --out data/advanced/ringdown --seed 261
```

Để tái tạo mức nhẹ, thay `ringdown` bằng `frame` ở cả hai vị trí. Dùng cùng seed cho hai mức để tách riêng ảnh hưởng của dao động tắt dần.

Nếu cần tạo dữ liệu gốc, chạy các lệnh sau trước bước trên. Giữ seed mặc định của từng YAML.

```bash
git clone https://github.com/tktran05/UAV-IMU-COMMON ../UAV-IMU-COMMON
git -C ../UAV-IMU-COMMON checkout --detach c47059396fa5ee0e4bf9a5efe253c481f34eb195
dest="$PWD/data/baseline/common_scoring"
mkdir -p "$dest"
(
  cd ../UAV-IMU-COMMON
  for name in hover line circle demo; do
    python -m src.data_generator.generate --config "configs/traj/$name.yaml" --out "$dest/$name"
  done
)
```

Seed bổ sung mặc định là 261. Dùng `default_rng([seed, stream])` với stream 1–4 theo thứ tự bảng, sinh gyro trước rồi đến accel. Dao động tắt dần dùng luồng riêng `default_rng([seed, stream, 1])`, thông số trong `meta.ringdown`. Thay seed chỉ đổi kích thích ngẫu nhiên. Giữ `meta.seed` của COMMON, lưu seed bổ sung và cấu hình trong `meta.frame_resonance`.

## 4. Đọc dữ liệu

- Thuật toán chỉ đọc `<name>_input.npz`. Các trường gồm `t` (N,), `gyro_meas` (N,3) rad/s, `acc_meas` (N,3) m/s², `motor_speed` (N,4) rad/s và `meta` JSON. Tần số bốn ca là 2 kHz.
- `<name>_truth.npz` dành cho scorer. Các trường `*_vib` đã chứa rung khung, `*_noise` vẫn là nhiễu trắng. Giữ nguyên `*_true` và các trường mô tả chuyển động.
- `meta.group` là `tune` hoặc `test`. `meta.case` là `<profile>_<group>`, ví dụ `ringdown_test`. Scorer của nhóm nhận diện đây là dữ liệu ngoài COMMON.

### Tự kiểm tra

```bash
python -m unittest discover -s tests -p 'test_data_generator.py'
```

Khi so hai mức cùng seed, lấy phép đo `ringdown` trừ `frame` để quan sát riêng từng đợt tắt dần. RMS phần chênh lệch trên ba trục phải bằng 1,8% RMS rung motor gốc của cảm biến tương ứng. Phép đo ở giây đầu và tốc độ motor phải giống bản gốc. Kiểm tra lại đẳng thức `meas = true + vib + noise` cho cả gyro và accel. Các trường `meta.summary` ghi RMS rung khung, dao động tắt dần nếu có và rung tổng.

## 5. Kiểm tra mức thử thách

M1 gyro (°/s) trên cùng bốn bản ghi với seed bổ sung 261. B1 và RLS + LP100 là hai mốc đối chứng khi thiết kế dữ liệu. Cả hai giữ nguyên cấu hình giữa các mức. Dữ liệu test chỉ dùng để báo cáo.

| Ca | B1 frame | B1 ringdown | RLS + LP100 frame | RLS + LP100 ringdown |
|---|---:|---:|---:|---:|
| hover | 0,0736 | 0,1378 | 0,0693 | 0,1356 |
| line | 0,1175 | 0,1544 | 0,1157 | 0,1530 |
| circle | 0,0862 | 0,1464 | 0,0841 | 0,1455 |
| demo | 0,5050 | 0,5164 | 0,5045 | 0,5159 |
| **Trung bình** | **0,1956** | **0,2388** | **0,1934** | **0,2375** |

Với `ringdown`, M1 tăng 22,1% trên B1 và 22,8% trên RLS + LP100 so với `frame`. Tác động rõ nhất ở hover, nơi chuyển động sạch gần bằng 0. M2 của hai bộ lọc ở ba ca chuyển động nằm trong khoảng 2,20–2,24 ms. Hover không tính M2. M3 gyro của RLS + LP100 từ −29,23 đến −29,14 dB, thấp hơn ngưỡng B1 trên từng ca. M3 đo từ 100 Hz nên ít nhạy với các đợt rung mới. Đây là kết quả trên một seed mô phỏng.


## 6. Kết quả của nhóm 1C với FIR thích nghi

Trên hai ca ringdown giữ riêng, M1 gyro của Motion FIR là 0,0794 °/s ở circle và 0,3049 °/s ở demo. Cả hai đạt M2 và M3. M1 trung bình 0,1922 °/s so với 0,3307 °/s của RLS + LP100. Xem `reports/cross_test.md` và `src/algorithm/README.md` trong repo của nhóm.
