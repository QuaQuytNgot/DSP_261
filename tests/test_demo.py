import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from src.demo.data import MAX_TRACE_POINTS, DemoData, _plot_points
from src.imu_data import save_filtered


class DemoTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        case_dir = self.root / "cases"
        case_dir.mkdir()
        self.config = self.root / "demo.yaml"
        self.dataset = DemoData(case_dir, self.config)
        self.t = np.arange(4000) / 2000
        self.truth = np.zeros((len(self.t), 6))
        self.truth[:, 5] = 9.81
        self.noise = np.sin(2 * np.pi * 150 * self.t)[:, None] * np.ones((1, 6))
        raw = self.truth + self.noise
        metadata = json.dumps({
            "fs": 2000,
            "version": "1.0.0",
            "common": {"vibration": {"harmonics": [1.0, 0.5, 0.25]}},
        })
        for case in ("line", "no-truth"):
            np.savez(
                case_dir / f"{case}_input.npz", t=self.t,
                gyro_meas=raw[:, :3], acc_meas=raw[:, 3:],
                motor_speed=np.full((len(self.t), 4), 2 * np.pi * 150),
                meta=metadata,
            )
        np.savez(
            case_dir / "line_truth.npz", t=self.t, gyro_true=self.truth[:, :3],
            acc_true=self.truth[:, 3:], seg_id=(self.t >= 1).astype(int),
            seg_names=["0:hover", "1:goto"], meta=metadata,
        )
        self.profiles = {"lp": {"label": "Low-pass", "filter": {"method": "lowpass", "cutoff_hz": 40}}}
        self.write_config()

    def write_config(self):
        self.config.write_text(json.dumps({"profiles": self.profiles}), encoding="utf-8")

    def test_add_and_remove_saved_filter_from_live_catalog(self):
        variants = self.root / "variants"
        save_filtered(variants / "line_filtered.npz", self.t, self.truth + self.noise / 2)
        self.profiles["custom"] = {"label": "New filter", "output_dir": "variants"}
        self.write_config()
        self.assertEqual(self.dataset.catalog()["profiles"][1]["cases"], ["line"])

        view = self.dataset.view("line", "acc_z", primary="custom", start=0.2, end=0.6)
        self.assertEqual(view["window"]["samples"], 801)
        self.assertAlmostEqual(view["scores"][1]["delta_snr_db"], 10 * np.log10(4))
        self.assertEqual(view["spectrum"], "residual")
        self.assertEqual(view["bands"][0], {"order": 1, "low": 150.0, "high": 150.0})

        save_filtered(variants / "line_filtered.npz", self.t, self.truth + self.noise / 4)
        updated = self.dataset.view("line", "acc_z", primary="custom", start=0.2, end=0.6)
        self.assertAlmostEqual(updated["scores"][1]["delta_snr_db"], 10 * np.log10(16))

        del self.profiles["custom"]
        self.write_config()
        self.assertEqual([profile["id"] for profile in self.dataset.catalog()["profiles"]], ["lp"])

    def test_computed_filter_preserves_state_when_the_window_moves(self):
        full = self.dataset.view("line", "gyro_x", primary="lp", start=0, end=1.49)
        zoom = self.dataset.view("line", "gyro_x", primary="lp", start=1, end=1.49)
        np.testing.assert_array_equal(full["traces"][-1]["time"]["y"][2000:], zoom["traces"][-1]["time"]["y"])

    def test_input_only_dataset_can_show_psd(self):
        view = self.dataset.view("no-truth", "gyro_y", primary="lp")
        self.assertEqual(view["spectrum"], "signal")
        self.assertEqual(view["scores"], [])
        self.assertFalse(view["truth"])
        self.assertTrue(view["traces"][-1]["frequency"]["x"])

    def test_long_trace_keeps_extrema_and_endpoints(self):
        time = np.arange(10000) / 2000
        values = np.zeros_like(time)
        values[5379], values[5401] = 8, -9
        trace = _plot_points(time, values)
        self.assertLessEqual(len(trace["x"]), MAX_TRACE_POINTS)
        self.assertEqual((trace["x"][0], trace["x"][-1]), (time[0], time[-1]))
        self.assertEqual((min(trace["y"]), max(trace["y"])), (-9, 8))


if __name__ == "__main__":
    unittest.main()
