# Team 1C · Advanced data generator for load-dependent frame vibration and UAV ringdown

**Version 2 · UAV-IMU-COMMON 1.0.0 · Scoring protocol 0.2.4**

After a brief impulse the IMU mount may keep vibrating as it settles. Can a filter distinguish this vibration from motion when both occur below 80 Hz?

- `frame` adds mild load-dependent frame vibration at 110–130 Hz.
- `ringdown` is the default. It adds decaying oscillations at 68–86 Hz on top of `frame`. Some energy enters the M1 band. Lowering the cutoff to reject vibration can increase M2 delay.

## 1. Scope

COMMON simulates the UAV trajectory and dynamics, clean IMU signals, three motor harmonics and white noise. Our generator reads four COMMON pairs and adds vibration to both sensors. It preserves the trajectory, clean signals, RPM, white noise, sampling rate and first second of calibration.

Random excitation drives a frame resonance with fixed center frequency and amplitude that varies with motor load. A brief mid-flight surge tests the response to changing vibration even during hover. Frequencies and amplitudes are experimental choices awaiting measurements on a real UAV. The model affects IMU measurements only, without feedback into the dynamics.

| Folder | Flight | COMMON seed | Purpose |
|---|---|---:|---|
| tune | hover | 1 | Observe vibration at rest |
| tune | line | 2 | Check acceleration and braking |
| test | circle | 3 | Check continuous turning |
| test | demo | 42 | Check transitions between flight modes |

Tune only on `tune`. Use the same configuration for all flights. All four are advanced cases outside the COMMON ranking.

### From COMMON recordings to challenge data

```text
COMMON input + truth ── validate timestamps, metadata and signal components
           │
           ├── Motor speeds → relative load → frame vibration r
           ├── Independent seed stream → ringdown bursts q
           │
           └── Add r (frame) or r + q (ringdown) to measurements and vibration
                     ├── input → filter
                     └── truth → scorer
```

The generator (`src/data_generator/generate.py`) requires all four pairs. Each must last at least four seconds at a sampling rate above 260 Hz to keep the 110–130 Hz band below Nyquist. Each run creates eight NPZ files and a README with the profile and seed. It moves the temporary directory into place only after all four flights succeed.

## 2. Equations

### Load-dependent frame vibration

For each sensor, generate three independent standard Gaussian sequences and filter them through a 110–130 Hz Butterworth band-pass filter to obtain $z[n]$. Use `butter(3, [110, 130], btype="bandpass", fs=fs, output="sos")` followed by `sosfilt`. Read $f_s$ from `meta.fs`.

Let $t$ denote time in seconds, $T$ the final timestamp and $S(x)=\sin^2(\pi\,\mathrm{clip}(x,0,1))$. With hover motor angular speed $\omega_h$, compute

$$
L[n]=\frac{1}{4}\sum_{m=1}^{4}\left(\frac{\omega_m[n]}{\omega_h}\right)^2
$$

$$
A(t)=\sin^2\left(\frac{\pi}{2}\,\mathrm{clip}\left(\frac{t-1}{0.5},0,1\right)\right),
\quad
u[n]=z[n] L[n] A(t)\left[1+S\left(\frac{t/T-0.4}{0.2}\right)\right].
$$

- $L$ estimates relative load from the four squared motor speeds.
- $A$ leaves the first second unchanged, then rises smoothly from 0 to 1 over 0.5 seconds.
- Between 40% and 60% of the flight, the excitation multiplier rises from 1 to 2 and returns to 1. In a 20-second hover this spans seconds 8–12.

Let $v$ be the original motor vibration. Normalize over the whole recording, pooling three axes separately for each sensor.

$$
r=0.06\,\mathrm{RMS}(v)\frac{u}{\mathrm{RMS}(u)},\qquad
v_{new}=v+r,\qquad y_{new}=x_{true}+v_{new}+e_{white}.
$$

The added component has 6% of the original RMS. The total RMS change depends on the combination of signals. Full-record normalization only occurs during data generation.

### Ringdown

Starting at one second, divide time into 1.5-second intervals. Choose an impulse 0.05–0.40 seconds after each interval starts. Use only intervals starting before $T-1$. Draw each frequency $f_j$ uniformly from 68–86 Hz and each decay constant $\tau_j$ uniformly from 70–140 ms. With $s=t-t_j$,

$$
d_j(t)=a_j e^{-s/\tau_j}\sin(2\pi f_j s),\qquad 0\le s<7\tau_j.
$$

Outside this interval, $d_j=0$. Both sensors share timing, frequency and decay. Each has its own direction $a_j$ drawn from three standard Gaussian values and normalized to unit length. This models repeated excitations with different responses.

Sum the bursts as $d=\sum_j d_j$. For each sensor the added component and final vibration are

$$
q=0.018\,\mathrm{RMS}(v)\frac{d}{\mathrm{RMS}(d)},\qquad v_{new}=v+r+q.
$$

The 1.8% ratio applies to RMS over the entire recording. Instantaneous amplitudes can be higher because energy concentrates in short bursts. Only `*_vib` and `*_meas` change among the signal arrays. White noise and motion are preserved.

## 3. Reproduction

Install Python ≥ 3.10 and run `python -m pip install -r requirements.txt` in DSP_261. If the four original pairs are already in `data/baseline/common_scoring/`, run this command from the repository root. Choose a fresh output directory each time.

```bash
python -m src.data_generator.generate --source data/baseline/common_scoring \
  --profile ringdown --out data/advanced/ringdown --seed 261
```

For the milder profile, replace both occurrences of `ringdown` with `frame`. Keep the same seed to isolate the effect of ringdown.

To generate the original data, run the following commands first. Keep each YAML file’s default seed.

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

The default additional seed is 261. Use `default_rng([seed, stream])` with streams 1–4 in table order, generating gyroscope data before accelerometer data. Ringdown uses `default_rng([seed, stream, 1])` and stores settings in `meta.ringdown`. Changing the seed affects only random excitation. Preserve COMMON’s `meta.seed` and store the extra seed and configuration in `meta.frame_resonance`.

## 4. Reading the data

- The algorithm reads only `<name>_input.npz`. Fields are `t` (N,), `gyro_meas` (N,3) rad/s, `acc_meas` (N,3) m/s², `motor_speed` (N,4) rad/s and JSON `meta`. All four flights use 2 kHz.
- The scorer reads `<name>_truth.npz`. The `*_vib` fields include frame vibration and `*_noise` contains the original white noise. The `*_true` and motion fields remain unchanged.
- `meta.group` is `tune` or `test`. The `meta.case` value is `<profile>_<group>`, for example `ringdown_test`. Our scorer excludes these cases from COMMON.

### Self-check

```bash
python -m unittest discover -s tests -p 'test_data_generator.py'
```

With identical seeds, subtract `frame` from `ringdown` to isolate the bursts. Across all three axes the difference RMS should be 1.8% of the original motor vibration RMS for that sensor. Verify the first second of measurements and all motor speeds match the originals. Check `meas = true + vib + noise` for both sensors. The `meta.summary` fields report RMS for frame vibration, ringdown where present and total vibration.

## 5. Challenge difficulty

The table shows gyroscope M1 (°/s) on the same four recordings with additional seed 261. B1 and RLS + LP100 served as controls during generator design. Both kept identical settings across profiles. Test cases were used only for reporting.

| Flight | B1 frame | B1 ringdown | RLS + LP100 frame | RLS + LP100 ringdown |
|---|---:|---:|---:|---:|
| hover | 0.0736 | 0.1378 | 0.0693 | 0.1356 |
| line | 0.1175 | 0.1544 | 0.1157 | 0.1530 |
| circle | 0.0862 | 0.1464 | 0.0841 | 0.1455 |
| demo | 0.5050 | 0.5164 | 0.5045 | 0.5159 |
| **Mean** | **0.1956** | **0.2388** | **0.1934** | **0.2375** |

Compared with `frame`, `ringdown` raises M1 by 22.1% for B1 and 22.8% for RLS + LP100. Hover shows the largest effect because true motion is near zero. Both methods have M2 of 2.20–2.24 ms on the three moving flights. Hover has no M2. Gyroscope M3 for RLS + LP100 ranges from −29.23 to −29.14 dB, below B1 on each flight. M3 starts at 100 Hz and is less sensitive to the added bursts. These results use one simulation seed.


## 6. Team 1C adaptive FIR results

On the held-out ringdown flights, Motion FIR achieved gyroscope M1 of 0.0794 °/s on circle and 0.3049 °/s on demo. Both passed M2 and M3. Mean M1 was 0.1922 °/s versus 0.3307 °/s for RLS + LP100. See the [report](../../reports/cross_test-en.md) and [algorithm guide](../algorithm/README-en.md).
