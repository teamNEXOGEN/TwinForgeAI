"""Tests for dependency-graph + signed-signature component role classification & localization P/R."""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from twinforge import Engine
from twinforge.anomaly import PUMP_FAILURE_SIGNATURES, classify_component_roles, diagnose_fault
from twinforge.evaluate import fault_localization_precision_recall
from twinforge.profile import load_profile
from twinforge.simulate import PUMP_FAULT_MODES, generate_pump


class TestComponentRolesAndLocalizationPR(unittest.TestCase):
    def setUp(self) -> None:
        self.profile = load_profile()

    def test_bearing_wear_classifies_primary_secondary_and_healthy_without_truth(self) -> None:
        res = diagnose_fault(
            active_components=["bearing", "coupling", "shaft", "impeller"],
            signed_z={"vibration": 18.5, "bearing_temp": 16.8, "rpm": 0.1, "suction_pressure": 0.0, "flow_rate": 0.0},
            profile=self.profile,
            quality_flags={s: "ok" for s in self.profile["signals"]},
        )
        self.assertEqual(res["primary_components"], ["bearing"])
        self.assertEqual(set(res["secondary_components"]), {"coupling", "shaft", "impeller"})
        self.assertIn("motor", res["healthy_components"])
        for sec in ("coupling", "shaft", "impeller"):
            self.assertEqual(res["component_roles"][sec], "secondary")
            self.assertIn("possibly affected", res["role_reasons"][sec].lower())
            self.assertIn("vibration", res["role_reasons"][sec].lower())

    def test_all_nine_single_faults_and_multi_fault_end_to_end_localization_pr(self) -> None:
        eng = Engine(profile=self.profile)
        comp_for = {s.name: s.component for s in PUMP_FAILURE_SIGNATURES}
        cases: list[tuple[str, str | list[str], set[str]]] = [
            (f, f, {comp_for[f]}) for f in PUMP_FAULT_MODES
        ] + [
            ("multi_fault", ["bearing_wear", "overheating"], {"bearing", "motor"}),
        ]

        pred_sets: list[list[str]] = []
        true_sets: list[set[str]] = []
        det_flags: list[bool] = []
        labels: list[str] = []

        for name, fault, expected_comps in cases:
            df, _ = generate_pump(hours=60.0, seed=205, fault=fault, onset_h=24.0, fail_h=56.0)
            eng.reset()
            snap = None
            for i in range(0, 46 * 60, 30):
                snap = eng.ingest(df.iloc[i : i + 30].to_dict("records"))
            assert snap is not None
            prim = [c for c, v in snap["components"].items() if v["role"] == "primary"]
            self.assertEqual(set(prim), expected_comps, f"{name}: got primary={prim}, expected={expected_comps}")
            if name == "bearing_wear":
                sec = [c for c, v in snap["components"].items() if v["role"] == "secondary"]
                self.assertTrue({"coupling", "shaft", "impeller"} <= set(sec))
            pred_sets.append(prim)
            true_sets.append(expected_comps)
            det_flags.append(bool(prim))
            labels.append(name)

        pr = fault_localization_precision_recall(pred_sets, true_sets, det_flags, labels)
        self.assertEqual(pr["evaluated_runs"], 10)
        self.assertEqual(pr["micro_precision"], 1.0)
        self.assertEqual(pr["micro_recall"], 1.0)
        self.assertEqual(pr["micro_f1"], 1.0)
        self.assertEqual(pr["exact_match_accuracy"], 1.0)

    def test_localization_metric_penalizes_extra_secondaries_and_missed_multifault(self) -> None:
        pr = fault_localization_precision_recall(
            [["bearing", "coupling", "shaft", "impeller"], ["bearing"]],
            [{"bearing"}, {"bearing", "motor"}],
            [True, True],
            ["bearing_wear", "multi_fault"],
        )
        # TP=2, FP=3 (coupling, shaft, impeller), FN=1 (motor)
        self.assertAlmostEqual(pr["micro_precision"], 2 / 5, places=3)
        self.assertAlmostEqual(pr["micro_recall"], 2 / 3, places=3)
        self.assertEqual(pr["exact_matches"], 0)
        self.assertEqual(pr["per_fault"]["bearing_wear"]["precision"], 0.25)
        self.assertEqual(pr["per_fault"]["multi_fault"]["recall"], 0.5)


if __name__ == "__main__":
    unittest.main()
