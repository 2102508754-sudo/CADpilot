"""Unit tests verifying CADPilot Bridge JSON-RPC 2.0 contract directly (no network socket required)."""

import unittest
import os
import threading
from mock.mock_bridge import MockBridgeHTTPHandler, SimulatedCADState
from addin.core.units import (
    mm_to_cm,
    cm_to_mm,
    deg_to_rad,
    rad_to_deg,
    area_cm2_to_mm2,
    vol_cm3_to_mm3,
    point_mm_to_cm,
    point_cm_to_mm,
    bounding_box_cm_to_mm,
)
from addin.core.errors import (
    BridgeError,
    GeometryError,
    EntityNotFoundError,
    InvalidParamsError,
    NoActiveDesignError,
    format_exception_for_agent,
    GEOMETRY_ERROR,
    NO_ACTIVE_DESIGN,
    OPERATION_TIMEOUT,
    INVALID_REQUEST,
    METHOD_NOT_FOUND,
)
from addin.core.dispatcher import ToolDispatcher
from addin.core.server import CADPilotServer


class TestCADPilotBridgeDirectContract(unittest.TestCase):
    """Direct contract and logic test without socket network dependency."""

    def setUp(self):
        self.handler = MockBridgeHTTPHandler
        self.handler.cad_state = SimulatedCADState()

    def rpc(self, method, params=None, req_id=1):
        return self.handler.handle_rpc(self.handler, method, params or {}, req_id)

    def test_01_ping(self):
        resp = self.rpc("ping")
        self.assertEqual(resp.get("jsonrpc"), "2.0")
        self.assertIn("result", resp)
        self.assertEqual(resp["result"].get("status"), "ok")
        self.assertEqual(resp["result"].get("bridge_mode"), "mock")

    def test_02_create_sketch(self):
        resp = self.rpc("create_sketch", {
            "plane": "xy",
            "shapes": [
                {"type": "rectangle", "center": [0, 0], "width": 42.3, "height": 42.3}
            ]
        })
        self.assertEqual(resp.get("jsonrpc"), "2.0")
        res = resp.get("result", {})
        self.assertEqual(res.get("status"), "success")
        self.assertTrue(len(res.get("profiles", [])) > 0)
        bbox = res.get("bounding_box", {})
        self.assertEqual(bbox.get("dimensions"), [42.3, 42.3, 0.0])

    def test_03_extrude_profile(self):
        self.rpc("create_sketch", {
            "plane": "xy",
            "shapes": [{"type": "rectangle", "center": [0, 0], "width": 42.3, "height": 42.3}]
        })
        resp = self.rpc("extrude_profile", {"distance": 4.0})
        self.assertEqual(resp.get("jsonrpc"), "2.0")
        res = resp.get("result", {})
        self.assertEqual(res.get("status"), "success")
        self.assertEqual(res.get("bounding_box", {}).get("dimensions"), [42.3, 42.3, 4.0])

    def test_04_cut_hole(self):
        self.rpc("create_sketch", {
            "plane": "xy",
            "shapes": [{"type": "rectangle", "center": [0, 0], "width": 42.3, "height": 42.3}]
        })
        self.rpc("extrude_profile", {"distance": 4.0})
        resp = self.rpc("cut_hole", {"position": [0.0, 0.0], "diameter": 22.0})
        self.assertEqual(resp.get("jsonrpc"), "2.0")
        res = resp.get("result", {})
        self.assertEqual(res.get("status"), "success")
        self.assertEqual(res.get("hole_count"), 1)

    def test_05_apply_fillet_success(self):
        self.rpc("create_sketch", {
            "plane": "xy",
            "shapes": [{"type": "rectangle", "center": [0, 0], "width": 42.3, "height": 42.3}]
        })
        self.rpc("extrude_profile", {"distance": 4.0})
        resp = self.rpc("apply_fillet", {"radius": 1.5})
        self.assertEqual(resp.get("jsonrpc"), "2.0")
        self.assertEqual(resp.get("result", {}).get("status"), "success")

    def test_06_apply_fillet_oversize_error_hint(self):
        self.rpc("create_sketch", {
            "plane": "xy",
            "shapes": [{"type": "rectangle", "center": [0, 0], "width": 42.3, "height": 42.3}]
        })
        self.rpc("extrude_profile", {"distance": 4.0})
        # 50mm fillet on 4mm plate thickness should trigger structured error with hint
        resp = self.rpc("apply_fillet", {"radius": 50.0})
        self.assertIn("error", resp)
        err = resp["error"]
        self.assertEqual(err.get("code"), -32002)
        self.assertIn("hint", err.get("data", {}))
        self.assertIn("Reduce fillet radius", err["data"]["hint"])

    def test_07_inspect_brep(self):
        self.rpc("create_sketch", {
            "plane": "xy",
            "shapes": [{"type": "rectangle", "center": [0, 0], "width": 42.3, "height": 42.3}]
        })
        self.rpc("extrude_profile", {"distance": 4.0})
        self.rpc("cut_hole", {"position": [0.0, 0.0], "diameter": 22.0})
        resp = self.rpc("inspect_brep")
        self.assertEqual(resp.get("jsonrpc"), "2.0")
        res = resp.get("result", {})
        self.assertEqual(res.get("body_count"), 1)
        body = res["bodies"][0]
        self.assertEqual(len(body.get("cylindrical_features", [])), 1)

    def test_08_export_cad(self):
        self.rpc("create_sketch", {
            "plane": "xy",
            "shapes": [{"type": "rectangle", "center": [0, 0], "width": 42.3, "height": 42.3}]
        })
        self.rpc("extrude_profile", {"distance": 4.0})
        out_file = "/tmp/test_cadpilot_export.step"
        resp = self.rpc("export_cad", {"format": "step", "output_path": out_file})
        self.assertEqual(resp.get("jsonrpc"), "2.0")
        self.assertTrue(os.path.exists(out_file))

    def test_09_units_conversion(self):
        self.assertEqual(mm_to_cm(10.0), 1.0)
        self.assertEqual(cm_to_mm(1.0), 10.0)
        self.assertEqual(point_mm_to_cm([10.0, 20.0, 30.0]), [1.0, 2.0, 3.0])
        self.assertEqual(point_cm_to_mm([1.0, 2.0, 3.0]), [10.0, 20.0, 30.0])
        bbox = bounding_box_cm_to_mm([0.0, 0.0, 0.0], [4.23, 4.23, 0.4])
        self.assertEqual(bbox["dimensions"], [42.3, 42.3, 4.0])

    def test_10_structured_error_hints(self):
        exc = GeometryError(
            message="Impossible fillet",
            hint="Decrease radius to 1.0mm",
            tool="apply_fillet"
        )
        formatted = format_exception_for_agent(exc, tool_name="apply_fillet")
        self.assertEqual(formatted["code"], GEOMETRY_ERROR)
        self.assertEqual(formatted["data"]["hint"], "Decrease radius to 1.0mm")
        self.assertEqual(formatted["data"]["tool"], "apply_fillet")

    def test_11_units_area_volume_angle(self):
        self.assertAlmostEqual(area_cm2_to_mm2(1.0), 100.0)
        self.assertAlmostEqual(vol_cm3_to_mm3(1.0), 1000.0)
        self.assertAlmostEqual(rad_to_deg(deg_to_rad(90.0)), 90.0)

    def test_12_polygon_sketch_and_join_lbracket(self):
        # L-shaped polygon sketch
        sk = self.rpc("create_sketch", {
            "plane": "xz",
            "shapes": [{
                "type": "polygon",
                "points": [[0, 0], [50, 0], [50, 4], [4, 4], [4, 40], [0, 40]]
            }]
        })
        self.assertEqual(sk["result"]["status"], "success")
        self.assertGreater(sk["result"]["profiles"][0]["area_mm2"], 0)

        ext1 = self.rpc("extrude_profile", {"distance": 30.0, "operation": "new_body"})
        self.assertEqual(ext1["result"]["status"], "success")

        # Join a gusset
        self.rpc("create_sketch", {
            "plane": "xz",
            "shapes": [{"type": "polygon", "points": [[4, 4], [20, 4], [4, 20]]}]
        })
        ext2 = self.rpc("extrude_profile", {"distance": 4.0, "operation": "join"})
        self.assertEqual(ext2["result"]["status"], "success")
        self.assertEqual(len(ext2["result"]["body_ids"]), 1)

    def test_13_hole_out_of_bounds_and_reset_recovery(self):
        self.rpc("create_sketch", {
            "plane": "xy",
            "shapes": [{"type": "rectangle", "center": [0, 0], "width": 20.0, "height": 20.0}]
        })
        self.rpc("extrude_profile", {"distance": 4.0})
        bad_hole = self.rpc("cut_hole", {"position": [50.0, 0.0], "diameter": 5.0, "face": "top"})
        self.assertIn("error", bad_hole)
        self.assertEqual(bad_hole["error"]["code"], GEOMETRY_ERROR)
        self.assertIn("hint", bad_hole["error"]["data"])

        # Reset right after a deliberate failure
        rst = self.rpc("reset_design")
        self.assertEqual(rst["result"]["status"], "success")
        brep = self.rpc("inspect_brep")
        self.assertEqual(brep["result"]["body_count"], 0)

    def test_14_export_validation_errors(self):
        bad_path = self.rpc("export_cad", {"format": "step", "output_path": ""})
        self.assertEqual(bad_path["error"]["code"], -32602)
        bad_fmt = self.rpc("export_cad", {"format": "obj", "output_path": "/tmp/bad.obj"})
        self.assertEqual(bad_fmt["error"]["code"], -32602)

    def test_15_dispatcher_routing_and_metrics(self):
        disp = ToolDispatcher()
        ping_res = disp.dispatch({"jsonrpc": "2.0", "method": "ping", "params": {}, "id": 1})
        self.assertEqual(ping_res["result"]["status"], "ok")

        not_found = disp.dispatch({"jsonrpc": "2.0", "method": "nonexistent_tool", "params": {}, "id": 2})
        self.assertEqual(not_found["error"]["code"], METHOD_NOT_FOUND)

        bad_req = disp.dispatch({"jsonrpc": "2.0", "method": "", "params": {}, "id": 3})
        self.assertEqual(bad_req["error"]["code"], INVALID_REQUEST)

        # Verify NoActiveDesignError maps to -32000
        no_design = format_exception_for_agent(NoActiveDesignError(tool="create_sketch"), tool_name="create_sketch")
        self.assertEqual(no_design["code"], NO_ACTIVE_DESIGN)

        metrics_res = disp.dispatch({"jsonrpc": "2.0", "method": "get_metrics", "params": {}, "id": 4})
        self.assertEqual(metrics_res["result"]["status"], "success")
        self.assertEqual(metrics_res["result"]["metrics"]["ping"]["calls"], 1)

    def test_16_server_thread_sync_and_timeout_guard(self):
        # Test CADPilotServer correlation sync without opening a network socket
        srv = CADPilotServer.__new__(CADPilotServer)
        srv._lock = threading.Lock()
        srv.pending_requests = {}
        srv.timeout_seconds = 1.0

        disp = ToolDispatcher()

        def delegate_ok(corr_id: str):
            def worker():
                with srv._lock:
                    payload = srv.pending_requests[corr_id]["payload"]
                srv.complete_request(corr_id, disp.dispatch(payload))
            threading.Thread(target=worker, daemon=True).start()

        srv.request_delegate = delegate_ok
        resp = srv.execute_request({"jsonrpc": "2.0", "method": "ping", "params": {}, "id": 10})
        self.assertEqual(resp["result"]["status"], "ok")

        # Now test timeout guard when main thread never responds
        srv.timeout_seconds = 0.05
        srv.request_delegate = lambda corr_id: None
        timeout_resp = srv.execute_request({"jsonrpc": "2.0", "method": "ping", "params": {}, "id": 11})
        self.assertEqual(timeout_resp["error"]["code"], OPERATION_TIMEOUT)
        self.assertIn("hint", timeout_resp["error"]["data"])


if __name__ == "__main__":
    unittest.main()
