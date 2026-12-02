"""Internal JSON-RPC client used by the staged CAD service and tests."""

import json
import urllib.request
import urllib.error
from typing import Dict, Any, Optional, List


class CADPilotClient:
    """Client for CADPilot JSON-RPC Bridge.

    Supports network HTTP calls (default) or in-process mock mode (when url='mock'
    or when running in sandboxed/offline environments).
    """

    def __init__(self, endpoint_url: str = "http://127.0.0.1:9090/", *, allow_mock_fallback: bool = True):
        self.endpoint_url = endpoint_url
        self.allow_mock_fallback = allow_mock_fallback
        self._request_counter = 0
        self._in_process_handler = None
        if self.endpoint_url == "mock":
            from mock.mock_bridge import MockBridgeHTTPHandler
            self._in_process_handler = MockBridgeHTTPHandler

    def call(self, method: str, params: Optional[Dict[str, Any]] = None, timeout: float = 35.0) -> Dict[str, Any]:
        """Sends a JSON-RPC 2.0 call over HTTP POST or in-process mock."""
        self._request_counter += 1
        payload = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params if params is not None else {},
            "id": self._request_counter
        }

        if self._in_process_handler is not None:
            return self._in_process_handler.handle_rpc(
                self._in_process_handler,
                method,
                payload["params"],
                payload["id"]
            )

        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.endpoint_url,
            data=data,
            headers={"Content-Type": "application/json"}
        )

        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                resp_bytes = response.read()
                return json.loads(resp_bytes.decode("utf-8"))
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8")
            try:
                return json.loads(err_body)
            except Exception:
                raise RuntimeError(f"HTTP Error {e.code}: {err_body}")
        except urllib.error.URLError as e:
            if not self.allow_mock_fallback:
                raise ConnectionError(
                    f"Could not connect to CADPilot Bridge at {self.endpoint_url}: {e.reason}"
                ) from e
            # Fallback to in-process mock if server is not reachable
            try:
                from mock.mock_bridge import MockBridgeHTTPHandler
                print(f"[i] Bridge not running on {self.endpoint_url} ({e.reason}). Falling back to in-process Mock Bridge...")
                self._in_process_handler = MockBridgeHTTPHandler
                return self._in_process_handler.handle_rpc(
                    self._in_process_handler,
                    method,
                    payload["params"],
                    payload["id"]
                )
            except Exception:
                raise ConnectionError(f"Could not connect to CADPilot Bridge at {self.endpoint_url}: {e.reason}")

    def ping(self) -> Dict[str, Any]:
        return self.call("ping")

    def reset_design(self, save_existing: bool = False) -> Dict[str, Any]:
        return self.call("reset_design", {"save_existing": save_existing})

    def create_sketch(self, plane: str, shapes: List[Dict[str, Any]]) -> Dict[str, Any]:
        return self.call("create_sketch", {"plane": plane, "shapes": shapes})

    def extrude_profile(self, profile_id: str = "all", distance: float = 10.0, operation: str = "new_body") -> Dict[str, Any]:
        return self.call("extrude_profile", {"profile_id": profile_id, "distance": distance, "operation": operation})

    def cut_hole(self, position: List[float], diameter: float, depth: Any = "through", face: str = "xy") -> Dict[str, Any]:
        return self.call("cut_hole", {"position": position, "diameter": diameter, "depth": depth, "face": face})

    def apply_fillet(self, target: str = "all_vertical_edges", radius: float = 1.0) -> Dict[str, Any]:
        return self.call("apply_fillet", {"target": target, "radius": radius})

    def inspect_brep(self, target_body: str = "all") -> Dict[str, Any]:
        return self.call("inspect_brep", {"target_body": target_body})

    def export_cad(self, format: str = "step", output_path: str = "/tmp/part.step") -> Dict[str, Any]:
        return self.call("export_cad", {"format": format, "output_path": output_path})

    def get_metrics(self) -> Dict[str, Any]:
        return self.call("get_metrics")
