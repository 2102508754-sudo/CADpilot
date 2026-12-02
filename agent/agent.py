"""CAD generation runner for offline evaluation and automated tests."""

from typing import Optional

from agent.state import CADState, create_initial_cad_state
from agent.graph import build_langgraph_app, StandaloneCADStateMachine
from client.test_client import CADPilotClient


class CADPilotAgent:
    """Autonomous CAD Generation Agent for Fusion 360 Bridge."""

    def __init__(self, endpoint_url: str = "mock", client: Optional[CADPilotClient] = None, verbose: bool = True):
        self.endpoint_url = endpoint_url
        self.client = client or CADPilotClient(endpoint_url=endpoint_url)
        self.verbose = verbose

        # Try to use LangGraph app if installed, otherwise fallback to Standalone runner
        self.app = build_langgraph_app(endpoint_url=endpoint_url, client=self.client)
        if self.app is None:
            self.app = StandaloneCADStateMachine(endpoint_url=endpoint_url, client=self.client)

    def log(self, message: str):
        if self.verbose:
            print(message)

    def run(self, prompt: str, *, export_path: Optional[str] = None) -> CADState:
        """Runs the CADPilot state machine on the user prompt."""
        self.log("\n========================================================")
        self.log("🤖 CADPilot Agent: Processing Request")
        self.log(f"📝 Prompt: \"{prompt}\"")
        self.log(f"🔗 Target Bridge: {self.endpoint_url}")
        self.log("========================================================\n")

        initial_state = create_initial_cad_state(prompt)
        if export_path is not None:
            initial_state["export_path_override"] = export_path

        # Execute state machine
        if hasattr(self.app, "invoke"):
            result_state = self.app.invoke(initial_state)
        else:
            raise RuntimeError("Agent runner application is invalid.")

        self._print_summary(result_state)
        return result_state

    def _print_summary(self, state: CADState):
        status = state.get("status", "unknown")
        if status == "completed":
            self.log("\n🎉 CAD Generation SUCCESSFUL!")
            spec = state.get("spec", {})
            self.log(f"📐 Part Type: {spec.get('part_type')} ({spec.get('shape_type')})")
            self.log(f"📏 Dimensions: {spec.get('dimensions')}")
            self.log(f"⭕ Holes Generated: {len(spec.get('holes', []))}")
            if spec.get("fillets"):
                self.log(f"✨ Fillets: {spec['fillets'].get('radius')}mm on {spec['fillets'].get('target')}")

            # Entity Token Summary
            entities = state.get("entities", {})
            sketches = entities.get("sketches", {})
            bodies = entities.get("bodies", {})
            lineage = entities.get("token_lineage", {})
            self.log(f"🔗 Entity Tokens: {len(sketches)} sketches, {len(bodies)} solid bodies, {len(lineage)} lineage relations")

            # Validation Metrics
            val = state.get("validation", {})
            if val:
                metrics = val.get("metrics", {})
                self.log(f"🔬 B-Rep Validation: {'PASSED ✅' if val.get('passed') else 'FAILED ❌'}")
                if metrics:
                    self.log(f"   - Actual Volume: {metrics.get('actual_volume_mm3')} mm³")
                    self.log(f"   - Theoretical Volume: {metrics.get('theoretical_volume_mm3')} mm³ (dev: {metrics.get('volume_diff_pct')}%)")
                    self.log(f"   - Cylindrical Faces (including fillets): {metrics.get('cylindrical_hole_count')}")

            # Export Artifact
            export = state.get("final_output", {}).get("export", {})
            if export:
                self.log(f"💾 Exported Artifact: {export.get('output_path')} ({export.get('file_size_bytes')} bytes)")
                if export.get("verified_on_disk"):
                    self.log("   - Artifact Verified On Disk: YES ✅")
        else:
            self.log(f"\n❌ CAD Generation FAILED with status: {status}")
            self.log(f"⚠️ Error: {state.get('error')}")
