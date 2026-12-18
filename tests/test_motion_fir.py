"""Streaming checks using the 1C challenge and the locked tuning scores."""

import csv
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from src.algorithm.filter import CausalImuFilter, FilterSpec, filter_dataset
from src.algorithm.submit import generate_submissions
from src.evaluator.challenge import RESULTS, RING, lock
from src.imu_data import load_config, read_input, read_shared_output


class SelectionTests(unittest.TestCase):
    def test_tuning_selection(self):
        with (RESULTS / "selection.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        best = min(rows, key=lambda r: (-int(r["gyro_pass"]), float(r["gyro_M1"])))
        self.assertEqual(best["trial"], lock()["trial"])
        self.assertEqual(json.loads((RESULTS / "locked.json").read_text()), lock())
        self.assertEqual(load_config()["filter"], {"method": lock()["method"]})


@unittest.skipUnless((RING / "tune/line_input.npz").exists(), "Generate 1C ringdown first")
class MotionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = read_input(RING / "tune/line_input.npz")
        cls.spec = FilterSpec("motion_fir")

    def test_one_sample_blocks_and_no_lookahead(self):
        x, rpm = self.d.samples[:2300], self.d.motor_speed[:2300]
        ref = CausalImuFilter(self.d.fs, self.spec).process(x, rpm)
        stream = CausalImuFilter(self.d.fs, self.spec)
        outputs = [stream.process(x[i:i+1], rpm[i:i+1]) for i in range(600)]
        outputs.append(stream.process(x[600:1517], rpm[600:1517]))
        np.testing.assert_allclose(np.vstack(outputs), ref[:1517], atol=1e-10, rtol=0)
        changed = x.copy()
        changed[1517:] = 0
        y = CausalImuFilter(self.d.fs, self.spec).process(changed, rpm)
        np.testing.assert_array_equal(y[:1517], ref[:1517])

    def test_no_rpm_dependency_and_constant_input(self):
        x, rpm = self.d.samples[:1200], self.d.motor_speed[:1200]
        a = CausalImuFilter(self.d.fs, self.spec).process(x, rpm)
        b = CausalImuFilter(self.d.fs, self.spec).process(x, np.zeros_like(rpm))
        np.testing.assert_array_equal(a, b)
        static = np.broadcast_to(x[0], x.shape)
        for fs in (1000, self.d.fs):
            y = CausalImuFilter(fs, self.spec).process(static, rpm)
            np.testing.assert_allclose(y, static, atol=1e-10, rtol=0)

    def test_project_submission(self):
        with tempfile.TemporaryDirectory() as output:
            paths = generate_submissions(RING / "tune", Path(output), "project", load_config(), "1C")
            path = next(path for path in paths if path.name == "line.npz")
            y, meta = read_shared_output(path, self.d.t)
            self.assertFalse(meta["uses_rpm"])
            self.assertEqual(meta["interface_version"], "0.2.4")
            self.assertEqual(meta["method_name"], "motion_fir")
            np.testing.assert_allclose(y, filter_dataset(self.d, self.spec, 127), atol=1e-10, rtol=0)
