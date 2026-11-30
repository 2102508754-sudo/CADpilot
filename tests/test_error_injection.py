"""Deliberate error-injection, hole-geometry, and evaluation harness tests."""

import os
import sys
import unittest

_repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _repo_root not in sys.path:
    sys.path.insert(0, _repo_root)

from agent.agent import CADPilotAgent
from benchmarks import load_prompt_by_id
from validation import (
    categorize_error,
    run_comparative_evaluation,
    run_oneshot_baseline_prompt,
    validate_edge_clearance,
    validate_hole_geometries,
)


class TestErrorInjectionAndEvaluation(unittest.TestCase):
    """Verify deliberate error injection, retry tracking, taxonomy, and baseline comparison."""

    def test_01_error_taxonomy_categorization(self):
        self.assertEqual(categorize_error("Fillet radius exceeds thickness", tool="apply_fillet"), "FILLET_OVERSIZE")
        self.assertEqual(categorize_error("Hole exceeds plate width boundary"), "BOUNDARY_VIOLATION")
        self.assertEqual(categorize_error("Hole #1 intersects Hole #2"), "HOLE_COLLISION")
        self.assertEqual(categorize_error("Entity not found", error_code=-32003), "ENTITY_NOT_FOUND")
        self.assertEqual(categorize_error("Export failed", error_code=-32004), "EXPORT_ERROR")
        self.assertEqual(categorize_error("Operation timed out", error_code=-32001), "TRANSPORT_TIMEOUT")

    def test_02_deliberate_error_injection_oversized_fillet_recovers(self):
        prompt = (
            "Create a 42.3mm NEMA 17 mount plate with 4mm thickness, 22mm center hole, "
            "4x M3 holes spaced 31mm apart, and 15mm fillets, export to /tmp/err_inj_fillet.step"
        )
        state = CADPilotAgent(endpoint_url="mock", verbose=False).run(prompt)
        self.assertEqual(state["status"], "completed")
        self.assertEqual(state["reflection"]["retry_count"], 1)
        self.assertLessEqual(state["reflection"]["retry_count"], 3)
        self.assertLessEqual(state["spec"]["fillets"]["radius"], 2.0)

    def test_03_deliberate_error_injection_out_of_bounds_hole(self):
        prompt = "Create a 30mm x 30mm x 4mm rectangular plate with a 40mm center hole, export to /tmp/err_inj_oob.step"
        state = CADPilotAgent(endpoint_url="mock", verbose=False).run(prompt)
        self.assertEqual(state["status"], "failed")
        self.assertGreaterEqual(state["reflection"]["retry_count"], 1)
        self.assertLessEqual(state["reflection"]["retry_count"], 3)
        self.assertFalse(state["feasibility"]["is_feasible"])

    def test_04_hole_geometry_and_edge_clearance_rules(self):
        detected = [
            {"diameter_mm": 22.0, "origin_mm": [0.0, 0.0, 0.0]},
            {"diameter_mm": 3.0, "origin_mm": [-15.5, -15.5, 0.0]},
            {"diameter_mm": 3.0, "origin_mm": [15.5, -15.5, 0.0]},
            {"diameter_mm": 3.0, "origin_mm": [15.5, 15.5, 0.0]},
            {"diameter_mm": 3.0, "origin_mm": [-15.5, 15.5, 0.0]},
        ]
        expected = [
            {"position_mm": [0.0, 0.0], "diameter_mm": 22.0},
            {"position_mm": [-15.5, -15.5], "diameter_mm": 3.0},
            {"position_mm": [15.5, -15.5], "diameter_mm": 3.0},
            {"position_mm": [15.5, 15.5], "diameter_mm": 3.0},
            {"position_mm": [-15.5, 15.5], "diameter_mm": 3.0},
        ]
        self.assertTrue(validate_hole_geometries(detected, expected).passed)
        self.assertTrue(validate_edge_clearance(detected, [42.3, 42.3, 4.0]).passed)

        # Shift hole out of tolerance
        bad_expected = [{"position_mm": [5.0, 5.0], "diameter_mm": 22.0}]
        self.assertFalse(validate_hole_geometries(detected, bad_expected).passed)

        # Edge clearance violation (< 1.0mm margin)
        thin_hole = [{"diameter_mm": 3.0, "origin_mm": [20.0, 0.0, 0.0]}]
        self.assertFalse(validate_edge_clearance(thin_hole, [42.3, 42.3, 4.0], min_clearance_mm=1.0).passed)

    def test_05_oneshot_baseline_vs_closed_loop_evaluation(self):
        bm29 = load_prompt_by_id("BM-029")
        oneshot = run_oneshot_baseline_prompt(bm29, endpoint_url="mock")
        self.assertFalse(oneshot.validation_passed)
        self.assertEqual(oneshot.execution_status, "failed")

        bm1 = load_prompt_by_id("BM-001")
        summary = run_comparative_evaluation(prompts=[bm1, bm29], endpoint_url="mock")
        self.assertEqual(summary["cadpilot_agent"]["validation_pass_count"], 2)
        self.assertEqual(summary["oneshot_baseline"]["validation_pass_count"], 1)
        self.assertEqual(summary["cadpilot_agent"]["validation_pass_rate_pct"], 100.0)
        self.assertEqual(summary["oneshot_baseline"]["validation_pass_rate_pct"], 50.0)


if __name__ == "__main__":
    unittest.main()
