import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from agent.nodes import brep_validator_node, export_node, feasibility_checker_node, planner_node, tool_executor_node
from agent.nodes.spec_extractor import spec_extractor_node
from agent.gemini_extractor import DEFAULT_MODEL, DIMENSIONS, GeminiExtractor
from agent.state import create_initial_cad_state


def plate_output():
    dimensions = dict.fromkeys(DIMENSIONS)
    dimensions.update(width=65, height=45, thickness=6)
    return {"issue": None, "spec": {
        "part_type": "mounting_plate", "shape_type": "rectangle", "base_plane": "xy",
        "center_x": 0, "center_y": 0, "dimensions": dimensions, "fillet": None,
        "holes": [{"x": 7, "y": 5, "diameter": 4, "depth_mm": None, "face": "xy"}],
    }}


def provider_response(result):
    return io.BytesIO(json.dumps({
        "candidates": [{"finishReason": "STOP", "content": {"parts": [
            {"text": "discard this thought", "thought": True}, {"text": json.dumps(result)},
        ]}}],
    }).encode())


class TestGeminiExtractor(unittest.TestCase):
    def setUp(self):
        self.extractor = GeminiExtractor("test-credential")
        self.state = create_initial_cad_state("Use my custom CAD brief.")
        self.state["export_path_override"] = "/tmp/cadpilot-controlled.step"

    @patch("agent.gemini_extractor.urlopen")
    def test_structured_output_drives_extraction(self, request):
        request.return_value = provider_response(plate_output())
        state = spec_extractor_node(self.state, extractor=self.extractor)
        self.assertEqual(state["status"], "checking")
        self.assertEqual(state["spec"]["dimensions"], {"width": 65, "height": 45, "thickness": 6})
        self.assertEqual(state["spec"]["holes"][0]["depth"], "through")
        self.assertEqual(state["spec"]["export"]["output_path"], "/tmp/cadpilot-controlled.step")
        payload = json.loads(request.call_args.args[0].data)
        self.assertEqual(payload["contents"][0]["parts"][0]["text"], "Use my custom CAD brief.")
        http_request = request.call_args.args[0]
        self.assertTrue(http_request.full_url.endswith(f"/{DEFAULT_MODEL}:generateContent"))
        self.assertEqual(http_request.get_header("X-goog-api-key"), "test-credential")
        config = payload["generationConfig"]
        self.assertEqual(config["responseMimeType"], "application/json")
        self.assertFalse(config["responseJsonSchema"]["additionalProperties"])

    @patch("agent.gemini_extractor.urlopen")
    def test_dimension_mismatch_stops_the_job(self, request):
        output = plate_output()
        output["spec"]["dimensions"]["width"] = None
        request.return_value = provider_response(output)
        state = spec_extractor_node(self.state, extractor=self.extractor)
        self.assertEqual(state["status"], "failed")
        self.assertIn("invalid CAD spec", state["error"])

    @patch("agent.gemini_extractor.urlopen")
    def test_unsupported_part_prompts_for_clarification(self, request):
        request.return_value = provider_response({"spec": None, "issue": "Provide a supported part."})
        state = spec_extractor_node(self.state, extractor=self.extractor)
        self.assertEqual(state["status"], "failed")
        self.assertIn("Provide a supported part.", state["error"])

    @patch("agent.gemini_extractor.urlopen")
    def test_api_error_is_reported_without_provider_body(self, request):
        request.side_effect = HTTPError("https://generativelanguage.googleapis.com", 401, "", {},
                                        io.BytesIO(b"internal details including test-credential"))
        state = spec_extractor_node(self.state, extractor=self.extractor)
        self.assertEqual(state["status"], "failed")
        self.assertIn("Check GEMINI_API_KEY", state["error"])
        self.assertNotIn("test-credential", state["error"])


    @patch("agent.gemini_extractor.urlopen")
    def test_cubes_use_the_rectangular_recipe(self, request):
        for prompt, edge in (("create a 4*4*4(in mm)cube", 4), ("Create a 10 m cube", 10_000)):
            with self.subTest(prompt=prompt), TemporaryDirectory() as output_dir:
                output = plate_output()
                output["spec"]["dimensions"].update(width=edge, height=edge, thickness=edge)
                output["spec"]["holes"] = []
                request.return_value = provider_response(output)
                state = create_initial_cad_state(prompt)
                export_path = Path(output_dir) / "cube.step"
                state["export_path_override"] = str(export_path)
                state = spec_extractor_node(state, extractor=self.extractor)
                state = feasibility_checker_node(state)
                self.assertEqual(state["status"], "planning", state.get("error"))
                for stage in (planner_node, tool_executor_node, brep_validator_node):
                    state = stage(state)
                self.assertTrue(state["validation"]["passed"], state.get("error"))
                body = state["final_output"]["brep"]["bodies"][0]
                self.assertEqual(body["bounding_box"]["dimensions"], [edge] * 3)
                state = export_node(state)
                self.assertEqual(state["status"], "completed")
                self.assertTrue(export_path.is_file())

    @patch("agent.gemini_extractor.urlopen")
    def test_a_rectangular_edge_over_ten_meters_is_rejected(self, request):
        output = plate_output()
        output["spec"]["dimensions"].update(width=10_001, height=10_000, thickness=10_000)
        output["spec"]["holes"] = []
        request.return_value = provider_response(output)
        state = spec_extractor_node(self.state, extractor=self.extractor)
        state = feasibility_checker_node(state)
        self.assertEqual(state["status"], "reflecting")
        self.assertIn("limited to 10 m", state["error"])
        self.assertFalse(state["plan"]["steps"])
