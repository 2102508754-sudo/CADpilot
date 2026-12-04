"""Local CAD tool service for n8n orchestration."""

import argparse
import errno
import json
import logging
import os
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from uuid import uuid4

from agent.nodes import (
    brep_validator_node,
    export_node,
    extract_spec_from_text,
    feasibility_checker_node,
    planner_node,
    reflection_node,
    spec_extractor_node,
    tool_executor_node,
)
from agent.gemini_extractor import DEFAULT_MODEL, GeminiExtractor
from agent.state import CADState, create_initial_cad_state
from client.test_client import CADPilotClient

MAX_REQUEST_BYTES = 32768
MAX_PROMPT_LENGTH = 4000
LEASE_SECONDS = 210

STAGES = {
    "extract": spec_extractor_node,
    "check": feasibility_checker_node,
    "plan": planner_node,
    "execute": tool_executor_node,
    "validate": brep_validator_node,
    "reflect": reflection_node,
    "export": export_node,
}
BRIDGE_STAGES = {"execute", "export"}


@dataclass
class Job:
    token: str
    state: CADState
    client: CADPilotClient
    deadline: float


class CADServer(HTTPServer):
    def __init__(self, port, bridge_mode, output_dir, extractor=None):
        super().__init__(("127.0.0.1", port), CADRequestHandler)
        self.bridge_mode = bridge_mode
        self.endpoint = "mock" if bridge_mode == "mock" else "http://127.0.0.1:9090/"
        self.output_dir = output_dir
        self.extractor = extractor or extract_spec_from_text
        self.extraction = (
            {"provider": "gemini", "model": extractor.model}
            if extractor is not None else {"provider": "rules", "model": None}
        )
        self.job = None


class CADRequestHandler(BaseHTTPRequestHandler):
    def reply(self, status, result):
        body = json.dumps(result).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def fail(self, status, message):
        self.reply(status, {"status": "failed", "error": message})

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= MAX_REQUEST_BYTES:
                raise ValueError
            request = json.loads(self.rfile.read(length))
            if not isinstance(request, dict):
                raise ValueError
        except ValueError:
            self.fail(400, "Provide a JSON object")
            return

        if self.server.job and time.monotonic() > self.server.job.deadline:
            self.server.job = None

        if self.path == "/jobs":
            self.start_job(request)
            return

        prefix = "/jobs/"
        if self.path.startswith(prefix):
            action = self.path[len(prefix):]
            if action in STAGES or action == "finish":
                self.run_stage(action, request)
                return
        self.fail(404, "Unknown endpoint")

    def start_job(self, request):
        prompt = request.get("prompt")
        if not isinstance(prompt, str) or not 0 < len(prompt.strip()) <= MAX_PROMPT_LENGTH:
            self.fail(400, "Provide a prompt of 1 to 4000 characters")
            return
        if self.server.job:
            self.fail(409, "Another CAD workflow is active. Retry after it finishes.")
            return

        client = CADPilotClient(self.server.endpoint, allow_mock_fallback=False)
        try:
            health = client.call("ping", timeout=5)
            mode = health.get("result", {}).get("bridge_mode")
        except (OSError, ValueError, RuntimeError):
            mode = None
        if mode != self.server.bridge_mode:
            self.fail(503, f"{self.server.bridge_mode} bridge unavailable")
            return

        path = self.server.output_dir / f"{uuid4().hex}.step"
        state = create_initial_cad_state(prompt.strip())
        state["export_path_override"] = str(path)
        self.server.job = Job(uuid4().hex, state, client, time.monotonic() + LEASE_SECONDS)
        self.reply(200, self.stage_result(self.server.job))

    def run_stage(self, action, request):
        job = self.server.job
        if not job or request.get("token") != job.token:
            self.fail(409, "CAD workflow lease expired or stage token was already used")
            return
        if action == "finish":
            self.server.job = None
            self.reply_with_job_result(job.state)
            return

        try:
            stage = STAGES[action]
            if action == "extract":
                job.state = stage(job.state, extractor=self.server.extractor)
            elif action in BRIDGE_STAGES:
                job.state = stage(job.state, client=job.client)
            else:
                job.state = stage(job.state)
        except Exception:
            self.server.job = None
            logging.exception("CAD stage %s raised an unexpected error", action)
            self.fail(500, f"Unexpected CAD error during {action}")
            return

        job.token = uuid4().hex
        self.reply(200, self.stage_result(job))

    def stage_result(self, job):
        state = job.state
        return {
            "token": job.token,
            "state_status": state["status"],
            "extraction": self.server.extraction,
            "spec": state.get("spec"),
            "feasibility": state.get("feasibility"),
            "plan": state.get("plan"),
            "observations": state.get("observations"),
            "validation": state.get("validation"),
            "retry_count": state.get("reflection", {}).get("retry_count", 0),
            "error": state.get("error"),
        }

    def reply_with_job_result(self, state):
        export = state.get("final_output", {}).get("export", {})
        path = Path(export["output_path"]) if export.get("output_path") else None
        completed = (
            state.get("status") == "completed"
            and path is not None and path.is_file() and path.stat().st_size > 0
        )
        self.reply(200 if completed else 422, {
            "status": "completed" if completed else "failed",
            "bridge_mode": self.server.bridge_mode,
            "extraction": self.server.extraction,
            "error": None if completed else state.get("error") or "STEP export was not written",
            "validation": state.get("validation", {}),
            "retry_count": state.get("reflection", {}).get("retry_count", 0),
            "export": export if completed else None,
        })


def gemini_api_key() -> str:
    """Read the key from the environment or the repository's local .env."""
    api_key = os.getenv("GEMINI_API_KEY")
    if api_key is not None:
        return api_key.strip()

    env_path = Path(__file__).resolve().parents[1] / ".env"
    try:
        contents = env_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""

    for line in contents.splitlines():
        name, separator, value = line.partition("=")
        if separator and name.strip() == "GEMINI_API_KEY":
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                return value[1:-1].strip()
            return value
    return ""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bridge", choices=("mock", "fusion"), default="mock")
    parser.add_argument("--extractor", choices=("gemini", "rules"), default="gemini",
                        help="Prompt extractor. Use rules for offline tests.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--output-dir", type=Path, default=Path("/tmp/cadpilot-n8n-exports"))
    args = parser.parse_args()
    extractor = None
    if args.extractor == "gemini":
        api_key = gemini_api_key()
        model = os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip()
        if not api_key:
            parser.error("Set GEMINI_API_KEY in .env or the environment, or use --extractor rules.")
        if not model:
            parser.error("GEMINI_MODEL cannot be empty.")
        extractor = GeminiExtractor(api_key, model)
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    try:
        server = CADServer(args.port, args.bridge, output_dir, extractor)
    except OSError as exc:
        if exc.errno != errno.EADDRINUSE:
            raise
        parser.exit(1, f"Port {args.port} is already in use. Stop the existing CADPilot backend before restarting.\n")
    with server:
        print(f"Serving {args.bridge} CAD stages on http://127.0.0.1:{server.server_port} "
              f"with {args.extractor} extraction", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
