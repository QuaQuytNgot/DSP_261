import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from scipy.signal import welch

from src.data_generator.generate import CASES, generate, generate_case, rms
from src.imu_data import read_input, read_truth


class FrameGeneratorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name)
        self.out = self.source / "challenge"
        t = np.arange(10000) / 1000
        vib = np.repeat(np.sin(2 * np.pi * 150 * t)[:, None], 3, axis=1)
        clean = np.zeros_like(vib)
        noise = np.random.default_rng(42).normal(0, .01, vib.shape)
        for name in CASES:
            meta = json.dumps(dict(name=name, fs=1000, seed=42, summary={},
                                   common={"drone": {"hover_rotor_hz": 150}}))
            np.savez(self.source / f"{name}_input.npz", meta=meta, t=t,
                     motor_speed=np.full((len(t), 4), 300 * np.pi),
                     gyro_meas=vib + noise, acc_meas=10 * vib + noise)
            np.savez(self.source / f"{name}_truth.npz", meta=meta, t=t,
                     gyro_true=clean, acc_true=clean, gyro_noise=noise, acc_noise=noise,
                     gyro_vib=vib, acc_vib=10 * vib, seg_names=["hover"],
                     seg_id=np.zeros(len(t), dtype=int))

    def test_split_and_signal_decomposition(self):
        generate(self.source, self.out, 261, profile="frame")
        with self.assertRaises(FileExistsError):
            generate(self.source, self.out, 262)
        for name, (group, _) in CASES.items():
            original = read_input(self.source / f"{name}_input.npz")
            data = read_input(self.out / group / f"{name}_input.npz")
            path = self.out / group / f"{name}_truth.npz"
            read_truth(path, data)
            self.assertEqual(data.meta["group"], group)
            np.testing.assert_array_equal(data.motor_speed, original.motor_speed)
            extra = data.samples - original.samples
            np.testing.assert_array_equal(extra[data.t <= 1], 0)
            with np.load(path) as new, np.load(self.source / path.name) as old:
                for sensor, cols in (("gyro", slice(0, 3)), ("acc", slice(3, 6))):
                    for part in ("true", "noise"):
                        key = f"{sensor}_{part}"
                        np.testing.assert_array_equal(new[key], old[key])
                    self.assertAlmostEqual(rms(extra[:, cols]) / rms(old[sensor + "_vib"]), .06)
                    total = sum(new[f"{sensor}_{part}"] for part in ("true", "vib", "noise"))
                    np.testing.assert_allclose(data.samples[:, cols], total, atol=1e-12)

    def test_seed_and_frequency_band(self):
        def recording(seed, folder):
            generate_case(self.source, folder, "line", seed, profile="frame")
            return read_input(folder / "tune/line_input.npz").samples

        first = recording(261, self.out)
        np.testing.assert_array_equal(first, recording(261, self.source / "repeat"))
        self.assertFalse(np.array_equal(first, recording(262, self.source / "other")))
        extra = first - read_input(self.source / "line_input.npz").samples
        freq, power = welch(extra, fs=1000, nperseg=1000, axis=0)
        band = (freq >= 110) & (freq <= 130)
        self.assertGreater(power[band].sum() / power.sum(), .8)

    def test_ringdown_adds_shared_transients_without_changing_frame(self):
        generate(self.source, self.out, 261)
        generate_case(self.source, self.source / "ref", "hover", 261, "frame")
        generate_case(self.source, self.source / "repeat", "hover", 261)
        data = read_input(self.out / "tune/hover_input.npz")
        ref = read_input(self.source / "ref/tune/hover_input.npz")
        repeat = read_input(self.source / "repeat/tune/hover_input.npz")
        np.testing.assert_array_equal(data.samples, repeat.samples)
        np.testing.assert_array_equal(data.motor_speed, ref.motor_speed)
        self.assertEqual(data.meta["case"], "ringdown_tune")
        pulses = data.samples - ref.samples
        np.testing.assert_array_equal(pulses[data.t <= 1], 0)
        np.testing.assert_array_equal(pulses[:, 0] != 0, pulses[:, 3] != 0)
        with np.load(self.source / "hover_truth.npz") as old, np.load(
            self.out / "tune/hover_truth.npz"
        ) as new:
            for sensor, cols in (("gyro", slice(0, 3)), ("acc", slice(3, 6))):
                self.assertAlmostEqual(rms(pulses[:, cols]) / rms(old[sensor + "_vib"]), .018)
                total = sum(new[f"{sensor}_{part}"] for part in ("true", "vib", "noise"))
                np.testing.assert_allclose(data.samples[:, cols], total, atol=1e-12)
        freq, power = welch(pulses, fs=data.fs, nperseg=1000, axis=0)
        band = (freq >= 65) & (freq <= 90)
        self.assertGreater(power[band].sum() / power.sum(), .8)

    def test_missing_pair_leaves_no_partial_output(self):
        (self.source / "demo_truth.npz").unlink()
        with self.assertRaises(FileNotFoundError):
            generate(self.source, self.out, 261)
        self.assertFalse(self.out.exists())
