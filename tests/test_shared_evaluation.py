import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from src.algorithm.submit import degraded_motor_speed, generate_submissions
from src.evaluator.metrics import baseline_b1, gyro_eligible, score_sensors
from src.evaluator.score import score_submissions
from src.imu_data import save_shared_output


FS = 1000.0


def truth_signal(t):
    values = 0.2 * np.sin(2 * np.pi * t[:, None] * np.arange(2, 8))
    values[:, 5] += 9.81
    return values


def vibration(t, frequency):
    return np.broadcast_to(np.sin(2 * np.pi * t * frequency)[:, None], (len(t), 6))


class MetricTests(unittest.TestCase):
    def setUp(self):
        self.t = np.arange(4000) / FS
        self.truth = truth_signal(self.t)
        self.measured = self.truth + vibration(self.t, 150)

    def test_bias_is_reported_separately_from_motion_rmse(self):
        bias = np.array([0.01, -0.025, 0.05, 0.1, 0.2, -0.3])
        scores = score_sensors(self.measured, self.truth + bias, self.truth, FS)
        np.testing.assert_allclose(scores["gyro"].bias, np.rad2deg(bias[:3]))
        np.testing.assert_allclose(scores["acc"].bias, bias[3:])
        self.assertLess(scores["gyro"].m1, 1e-10)
        self.assertLess(scores["acc"].m1, 1e-10)

    def test_m2_recovers_fractional_delay_and_uses_sampling_rate(self):
        delayed = truth_signal(self.t - 0.00425)
        scores = score_sensors(self.measured, delayed, self.truth, FS)
        for score in scores.values():
            self.assertAlmostEqual(score.m2_ms, 4.25, delta=0.10)
        self.assertFalse(gyro_eligible(scores["gyro"]))

    def test_m3_uses_only_the_vibration_band(self):
        measured = self.truth + vibration(self.t, 150) + vibration(self.t, 480)
        filtered = self.truth + 0.5 * vibration(self.t, 150) + 3 * vibration(self.t, 480)
        scores = score_sensors(measured, filtered, self.truth, FS)
        for score in scores.values():
            self.assertAlmostEqual(score.m3_db, 10 * np.log10(0.25), places=8)

    def test_hover_skips_delay_by_default(self):
        truth = np.broadcast_to([0, 0, 0, 0, 0, 9.81], self.truth.shape)
        measured = truth + vibration(self.t, 150)
        b1 = baseline_b1(measured, FS)
        legacy = score_sensors(measured, b1, truth, FS, skip_quiet_delay=False)
        current = score_sensors(measured, b1, truth, FS)
        self.assertIsNotNone(legacy["gyro"].m2_ms)
        self.assertIsNone(current["gyro"].m2_ms)
        self.assertIsNone(current["acc"].m2_ms)
        self.assertTrue(gyro_eligible(current["gyro"]))
        b0 = score_sensors(measured, measured, truth, FS, skip_quiet_delay=True)
        self.assertEqual(b0["gyro"].m3_db, 0)
        self.assertFalse(gyro_eligible(b0["gyro"]))

    def test_degraded_rpm_is_delayed_with_seeded_multiplicative_noise(self):
        speeds = np.arange(40, dtype=float).reshape(10, 4)
        delayed = np.vstack((speeds[[0, 0]], speeds[:-2]))
        expected = delayed * (1 + 0.01 * np.random.default_rng(0).standard_normal(speeds.shape))
        np.testing.assert_array_equal(degraded_motor_speed(speeds, FS), expected)
        np.testing.assert_array_equal(speeds.ravel(), np.arange(40))


class SharedScorerTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.data = self.root / "data"
        self.t = np.arange(3000) / FS
        self.truth = truth_signal(self.t)
        self.measured = self.truth + vibration(self.t, 150)
        self.write_case("common/line", None)
        self.write_case("advanced/medium/turn", "medium")

    def write_case(self, label, case):
        prefix = self.data / label
        prefix.parent.mkdir(parents=True, exist_ok=True)
        meta = {"fs": FS, "seed": 42}
        if case:
            meta["case"] = case
        payload = json.dumps(meta)
        np.savez_compressed(
            prefix.with_name(prefix.name + "_input.npz"), t=self.t,
            gyro_meas=self.measured[:, :3], acc_meas=self.measured[:, 3:],
            motor_speed=np.full((len(self.t), 4), 2 * np.pi * 150), meta=payload,
        )
        np.savez_compressed(
            prefix.with_name(prefix.name + "_truth.npz"), t=self.t,
            gyro_true=self.truth[:, :3], acc_true=self.truth[:, 3:], meta=payload,
        )

    def write_solution(
        self, directory, output, *, name="candidate", version="0.2.3", uses_rpm=False, rpm_mode="nominal",
    ):
        meta = {
            "team": "test", "method_name": name, "uses_rpm": uses_rpm or rpm_mode == "degraded",
            "interface_version": version, "rpm_mode": rpm_mode,
        }
        for filename in ("line.npz", "medium/turn.npz"):
            save_shared_output(directory / filename, output, meta)

    def test_runner_and_scorer_handle_common_advanced_and_ranking(self):
        b1, better, degraded = (self.root / name for name in ("B1", "better", "degraded"))
        generate_submissions(self.data, b1, "b1", {}, "test", method_name="B1")
        with np.load(b1 / "line.npz") as output:
            self.assertEqual(json.loads(output["meta"].item())["interface_version"], "0.2.4")
        self.write_solution(better, self.truth, name="reference")
        self.write_solution(degraded, self.truth, name="rpm test", rpm_mode="degraded")
        rows, errors = score_submissions([b1, better, degraded], self.data, "0.2.4")
        self.assertEqual(errors, [])
        summaries = [row for row in rows if row["dataset"] == "BASELINE_AVERAGE"]
        self.assertEqual([(row["method"], row.get("rank")) for row in summaries], [
            ("reference", 1), ("B1", 2), ("rpm test", None),
        ])
        self.assertEqual(len(rows), 15)
        self.assertTrue(all(row["eligible"] == "" for row in rows if row["sensor"] == "acc"))

    def test_team_input_with_minimal_metadata_and_truth(self):
        data = self.root / "team"
        data.mkdir()
        np.savez(data / "turn_input.npz", t=self.t, gyro_meas=self.measured[:, :3],
                 acc_meas=self.measured[:, 3:], motor_speed=np.full((len(self.t), 4), 940.0),
                 meta=json.dumps({"fs": FS, "group": "tune"}))
        np.savez(data / "turn_truth.npz", gyro_true=self.truth[:, :3], acc_true=self.truth[:, 3:])
        out = self.root / "rls"
        generate_submissions(data, out, "project", {"filter": {"method": "rls"}}, "test")
        rows, errors = score_submissions([out], data, "0.2.4")
        self.assertEqual(errors, [])
        self.assertEqual([row["sensor"] for row in rows], ["gyro", "acc"])
        self.assertTrue(all("rank" not in row for row in rows))

    def test_incompatible_submission_excludes_the_entire_common_average(self):
        directory = self.root / "incompatible"
        self.write_solution(directory, self.truth, version="0.2.4")
        rows, errors = score_submissions([directory], self.data, "0.2.3")
        self.assertEqual(len(errors), 2)
        self.assertTrue(all("does not match" in error for error in errors))
        self.assertEqual(rows[-1]["eligible"], "not scored")
        self.assertIsNone(rows[-1]["M1"])
        self.assertNotIn("rank", rows[-1])

    def test_short_submission_has_a_clear_validation_error(self):
        directory = self.root / "short"
        self.write_solution(directory, self.truth[:-1])
        rows, errors = score_submissions([directory], self.data, "0.2.3")
        self.assertEqual(len(errors), 2)
        self.assertIn("gyro_filt must be a real array with shape (3000, 3)", errors[0])
        self.assertEqual(rows[-1]["eligible"], "not scored")

    def test_missing_common_submission_cannot_rank(self):
        directory = self.root / "missing"
        self.write_solution(directory, self.truth)
        (directory / "line.npz").unlink()
        rows, errors = score_submissions([directory], self.data, "0.2.3")
        self.assertEqual(len(errors), 1)
        self.assertIn("line.npz", errors[0])
        self.assertEqual(rows[-1]["eligible"], "not scored")

    def test_invalid_optional_advanced_data_does_not_block_common_rank(self):
        directory = self.root / "solution"
        self.write_solution(directory, self.truth)
        path = self.data / "advanced/medium/turn_input.npz"
        np.savez(path, meta=json.dumps({"case": "medium", "fs": FS, "seed": 42}))
        rows, errors = score_submissions([directory], self.data, "0.2.3")
        self.assertEqual(len(errors), 1)
        self.assertIn("turn", errors[0])
        self.assertEqual(rows[-1]["rank"], 1)

    def test_missing_rpm_report_is_flagged_separately_from_rank(self):
        nominal, degraded = self.root / "nominal", self.root / "degraded"
        self.write_solution(nominal, self.truth, version="0.2.4", uses_rpm=True)
        rows, errors = score_submissions([nominal], self.data, "0.2.4")
        self.assertIn("degraded RPM companion", errors[0])
        self.assertEqual(rows[-1]["rank"], 1)

        self.write_solution(degraded, self.truth, version="0.2.4", uses_rpm=True)
        rows, errors = score_submissions([nominal], self.data, "0.2.4", degraded_submissions=[degraded])
        self.assertEqual(errors, [])
        self.assertEqual(rows[-2]["rank"], 1)
        self.assertEqual(rows[-1]["rpm_mode"], "degraded")
        self.assertNotIn("rank", rows[-1])


if __name__ == "__main__":
    unittest.main()
