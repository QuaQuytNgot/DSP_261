# Demo so sánh bộ lọc IMU

## Chạy demo

Từ thư mục gốc của `DSP_261`, cài thư viện demo và chạy máy chủ.

```bash
python -m pip install -r requirements-demo.txt
python -m src.demo.server
```

Mở [127.0.0.1:8051](http://127.0.0.1:8051). Demo đọc các bản ghi từ
`data/baseline/generated/`. Dùng `--data-dir đường/dẫn` để chọn thư mục
khác. Mỗi bản ghi cần `<ca>_input.npz`. Đặt `<ca>_truth.npz` cạnh file
đầu vào để hiện ground truth và chấm sai số. Xem cách sinh dữ liệu trong
[hướng dẫn chạy](usage.md#data-generation).

## Xem và xuất biểu đồ

- Chọn bản ghi, bộ lọc A và B, cảm biến và trục. Plotly hỗ trợ zoom và bật
  tắt từng đường qua chú giải.
- Chọn đoạn bay, giây đầu hoặc toàn bộ bản ghi. Đặt mốc `Từ` và `Đến` nếu
  muốn đo một khoảng cụ thể. RMSE và ΔSNR dùng toàn bộ các mẫu trong khoảng
  đã áp dụng và so với truth trên timestamp gốc.
- Dùng **Sai số** để xem phổ Welch của phần sai khác so với ground truth.
  Dùng **Tín hiệu** để xem PSD của chính các tín hiệu. Dải tô xanh thể hiện
  miền tần số của từng họa âm theo tốc độ bốn motor trong khoảng đã chọn.
- Bấm **Tải PNG** ở biểu đồ cần đưa vào báo cáo. Ảnh dùng cửa sổ zoom và
  các đường đang hiển thị.

Hai ảnh mẫu dùng trục gia tốc Z của `demo_s101`, từ 1,801 đến 4,8005 giây,
với RLS + low-pass 40 Hz và notch động + low-pass 40 Hz.
[Tín hiệu theo thời gian](../artifacts/demo/demo_s101_acc_z_time.png) ·
[Phổ Welch của sai số](../artifacts/demo/demo_s101_acc_z_residual_psd.png)

## Thêm, sửa hoặc gỡ phiên bản lọc

Các lựa chọn A/B lấy từ `profiles` trong [configs/demo.yaml](../configs/demo.yaml).
Thêm mục mới cho mỗi cách lọc rồi bấm **Nạp lại cấu hình** trên trang.
Dùng khóa khác nhau để so sánh hai biến thể có cùng thuật toán.

Ví dụ về hai mục có thể thêm dưới `profiles`.

```yaml
  rls-80:
    label: "RLS + LP 80 Hz"
    filter: {method: rls, ridge: 0.1, cutoff_hz: 80}
  rls-v2:
    label: "RLS v2 từ thử nghiệm mới"
    output_dir: ../data/baseline/generated/variants/rls-v2
```

`filter` dùng tham số của [CLI lọc](../src/algorithm/filter.py). Mục
`project_default: true` dùng cấu hình mặc định của
[configs/project.yaml](../configs/project.yaml). Demo chạy bộ lọc từ đầu
bản ghi rồi lấy khoảng xem để giữ đúng trạng thái nhân quả.

Với thuật toán mới, dùng `output_dir` trỏ tới thư mục chứa
`<ca>_filtered.npz` cho từng bản ghi. Đường dẫn tính từ thư mục chứa YAML.
Ví dụ, để hiện `rls-v2` cho `demo_s101`, tạo file
`data/baseline/generated/variants/rls-v2/demo_s101_filtered.npz`. File
chứa `t`, `gyro_filtered`, `acc_filtered` theo
[giao diện bộ lọc](interface.md#filter-output). Timestamp cần khớp với
file input. Đổi nhãn hoặc tham số bằng cách sửa mục YAML, gỡ phiên bản
bằng cách xóa mục đó.
