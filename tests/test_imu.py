import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from scipy.signal import iirnotch, lfilter, lfilter_zi

from src.algorithm.filter import CausalImuFilter, FilterSpec
from src.evaluator.benchmark import _choose
from src.evaluator.evaluate import error_metrics, motion_lag_ms
from src.imu_data import read_filtered, read_input, read_truth, save_filtered


FS = 2000.0
COMMON = {"drone": {"hover_rotor_hz": 150.0}, "vibration": {"harmonics": [1.0, 0.5, 0.25]}}
METHODS = (
    FilterSpec("raw"),
    FilterSpec("lowpass", cutoff_hz=80.0),
    FilterSpec("notch", cutoff_hz=80.0),
    FilterSpec("rls", cutoff_hz=80.0),
)


def example_flight():
    t = np.arange(6000) / FS
    omega = 2 * np.pi * (
        150 + np.maximum(t - 0.75, 0)[:, None] * np.array([-8, -3, 3, 8])
    )
    truth = np.repeat((0.2 * np.sin(2 * np.pi * 2 * t))[:, None], 6, axis=1)
    truth[:, 5] += 9.81
    phase = np.cumsum(omega, axis=0) / FS
    scale = (omega / (2 * np.pi * 150)) ** 2
    rng = np.random.default_rng(7)
    vibration = np.zeros_like(truth)
    for order, amplitude in enumerate(COMMON["vibration"]["harmonics"], start=1):
        offset = rng.uniform(0, 2 * np.pi, size=(4, 6))
        vibration += amplitude * (scale[:, :, None] * np.sin(order * phase[:, :, None] + offset)).sum(axis=1)
    return t, truth, omega, truth + vibration


class FilterTests(unittest.TestCase):
    def test_causality_and_block_boundaries(self):
        _, _, omega, samples = example_flight()
        boundary = 1701
        changed = samples.copy()
        changed_motors = omega.copy()
        changed[boundary:] += 5.0
        changed_motors[boundary:] *= 0.96
        for spec in METHODS:
            with self.subTest(spec=spec):
                baseline = CausalImuFilter(FS, spec, COMMON).process(samples, omega)
                alternative = CausalImuFilter(FS, spec, COMMON).process(changed, changed_motors)
                np.testing.assert_allclose(baseline[:boundary], alternative[:boundary], rtol=0, atol=1e-11)
                causal = CausalImuFilter(FS, spec, COMMON)
                streamed = np.vstack(
                    [
                        causal.process(samples[start:start + 127], omega[start:start + 127])
                        for start in range(0, len(samples), 127)
                    ]
                )
                np.testing.assert_allclose(baseline, streamed, rtol=0, atol=1e-10)

    def test_notch_matches_scipy_cascade_at_constant_speed(self):
        rng = np.random.default_rng(66)
        samples = rng.standard_normal((301, 6))
        frequencies = np.array([130.0, 145.0, 155.0, 170.0])
        omega = np.broadcast_to(2 * np.pi * frequencies, (len(samples), 4))
        bandwidth = 12.0
        expected = samples.copy()
        for center in (frequencies[:, None] * np.arange(1, 4)).ravel():
            b, a = iirnotch(center, center / bandwidth, fs=FS)
            zi = lfilter_zi(b, a)[:, None] * expected[0]
            expected, _ = lfilter(b, a, expected, axis=0, zi=zi)
        actual = CausalImuFilter(FS, FilterSpec("notch", bandwidth_hz=bandwidth), COMMON).process(samples, omega)
        np.testing.assert_allclose(actual, expected, atol=1e-11)

    def test_rls_rejects_moving_harmonics_and_preserves_gravity(self):
        t, truth, omega, samples = example_flight()
        filtered = CausalImuFilter(FS, FilterSpec("rls", ridge=0.1), COMMON).process(samples, omega)
        steady = t >= 2.0
        score = error_metrics(samples[steady], filtered[steady], truth[steady])
        self.assertGreater(score["mean_delta_snr_db"], 25.0)
        self.assertAlmostEqual(float(filtered[steady, 5].mean()), 9.81, places=2)


class DatasetTests(unittest.TestCase):
    def test_round_trip_and_mismatched_truth(self):
        t, truth, omega, samples = example_flight()
        meta = {"fs": FS, "seed": 7, "common": COMMON}
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            measured_path = folder / "sample_input.npz"
            filtered_path = folder / "sample_filtered.npz"
            truth_path = folder / "sample_truth.npz"
            np.savez(
                measured_path, t=t, gyro_meas=samples[:, :3], acc_meas=samples[:, 3:],
                motor_speed=omega, meta=json.dumps(meta),
            )
            measured = read_input(measured_path)
            save_filtered(filtered_path, measured.t, measured.samples)
            np.testing.assert_array_equal(read_filtered(filtered_path, t), samples)
            fields = {
                "t": t, "gyro_true": truth[:, :3], "acc_true": truth[:, 3:],
                "seg_id": np.zeros(len(t), dtype=int), "seg_names": ["0:hover"],
            }
            np.savez(truth_path, **fields, meta=json.dumps(meta))
            np.testing.assert_array_equal(read_truth(truth_path, measured).samples, truth)
            np.savez(truth_path, **fields, meta=json.dumps({**meta, "seed": 8}))
            with self.assertRaisesRegex(ValueError, "different generator runs"):
                read_truth(truth_path, measured)
            with self.assertRaisesRegex(ValueError, "timestamps"):
                read_filtered(filtered_path, t + 1 / FS)

    def test_lag_metric_and_snr_use_different_alignment(self):
        t = np.arange(4000) / FS
        reference = np.sin(2 * np.pi * 3.0 * t) + 0.4 * np.sin(2 * np.pi * 8.0 * t)
        estimate = np.r_[np.zeros(12), reference[:-12]]
        self.assertEqual(motion_lag_ms(reference, estimate, FS, 100), 6.0)
        truth = np.zeros((8, 6))
        score = error_metrics(truth + 2, truth + 1, truth)
        self.assertAlmostEqual(score["mean_delta_snr_db"], 10 * np.log10(4))

    def test_benchmark_prefers_lower_delay_within_the_snr_tie_window(self):
        def result(snr, delay, eligible=True):
            return {
                "eligible": eligible,
                "development": {"motion_mean_delta_snr_db": snr, "motion_p95_abs_lag_ms": delay},
                "timing": {"samples_per_second": 3000},
            }

        best_snr = result(30.0, 7.0)
        lower_delay = result(29.6, 5.0)
        same_delay = result(29.55, 5.0)
        too_far_from_best_snr = result(29.4, 1.0)
        ineligible = result(40.0, 1.0, eligible=False)
        rows = [best_snr, lower_delay, same_delay, too_far_from_best_snr, ineligible]
        self.assertIs(_choose(rows, 0.5), lower_delay)


if __name__ == "__main__":
    unittest.main()
