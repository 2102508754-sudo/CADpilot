"""Evaluation Harness & One-Shot Baseline Comparison for CADPilot.

Implements:
1. Error taxonomy categorization and retry budget (<= 3) tracking.
2. One-shot (single-pass, no feasibility/reflection loop) baseline execution
   using the exact same `extract_spec_from_text`, `generate_cad_plan`, and
   `execute_plan_steps` primitives for apples-to-apples comparison.
3. Comparative evaluation runner and CLI report generator.
"""

import argparse
import json
import time
from typing import Any, Dict, List, Optional

from agent.nodes.executor import execute_plan_steps
from agent.nodes.planner import generate_cad_plan
from agent.nodes.spec_extractor import extract_spec_from_text
from agent.state import create_initial_cad_state
from benchmarks import load_prompts
from client.test_client import CADPilotClient
from .benchmark_runner import BenchmarkRunResult, run_benchmark_prompt
from .rules import RuleResult, ValidationEngine, ValidationReport


def categorize_error(
    error_message: Optional[str],
    error_code: Optional[int] = None,
    tool: Optional[str] = None,
) -> str:
    """Map bridge or feasibility errors into a canonical CAD error taxonomy."""
    msg = (error_message or "").lower()
    if error_code == -32001 or "timeout" in msg:
        return "TRANSPORT_TIMEOUT"
    if error_code == -32003 or "not found" in msg:
        return "ENTITY_NOT_FOUND"
    if error_code == -32004 or tool == "export_cad" or "export" in msg:
        return "EXPORT_ERROR"
    if "fillet" in msg or tool == "apply_fillet":
        return "FILLET_OVERSIZE"
    if "intersects hole" in msg or "collision" in msg:
        return "HOLE_COLLISION"
    if "exceeds plate" in msg or "protrudes" in msg or "out of bounds" in msg or "boundary" in msg:
        return "BOUNDARY_VIOLATION"
    if "thickness" in msg or "width" in msg or "height" in msg or "diameter" in msg:
        return "INVALID_DIMENSIONS"
    return "OTHER"


def run_oneshot_baseline_prompt(
    prompt_entry: Dict[str, Any],
    endpoint_url: str = "mock",
    volume_tolerance_pct: Optional[float] = None,
    force_execute: bool = False,
) -> BenchmarkRunResult:
    """Execute a prompt in one-shot mode (no feasibility checker, no reflection retries)."""
    pid = str(prompt_entry.get("id", "CUSTOM"))
    title = str(prompt_entry.get("title", "Custom Prompt"))
    part_family = str(prompt_entry.get("part_family", "custom"))
    complexity = str(prompt_entry.get("complexity", "medium"))
    readiness = str(prompt_entry.get("execution_readiness", "ready"))
    expected_outcome = dict(prompt_entry.get("expected_outcome", {}))

    if readiness == "phase5_pending" and not force_execute:
        msg = f"Prompt {pid} ({part_family}) was skipped because it has the dataset’s Phase 5 pending label."
        return BenchmarkRunResult(
            prompt_id=pid,
            title=title,
            part_family=part_family,
            complexity=complexity,
            execution_readiness=readiness,
            execution_status="pending_phase5",
            validation_passed=False,
            validation_report=ValidationReport(
                passed=False,
                rules=[RuleResult(rule_name="phase5_readiness", passed=False, message=msg)],
                warnings=[msg],
            ).to_dict(),
            notes=msg,
        )

    if volume_tolerance_pct is not None:
        expected_outcome["volume_tolerance_pct"] = float(volume_tolerance_pct)

    start_time = time.perf_counter()
    state = create_initial_cad_state(prompt_entry["prompt"])
    spec = extract_spec_from_text(prompt_entry["prompt"])
    state["spec"] = spec.to_dict()
    plan = generate_cad_plan(spec)
    state["plan"] = plan.to_dict()
    state = execute_plan_steps(state, endpoint_url=endpoint_url)
    elapsed = round(time.perf_counter() - start_time, 4)

    status = str(state.get("status", "failed"))
    final_output = state.get("final_output", {})
    should_succeed = bool(expected_outcome.get("should_succeed", True))

    if not should_succeed:
        rejected = status != "completed"
        rule = RuleResult(
            rule_name="expected_rejection_validation",
            passed=rejected,
            expected="failed",
            actual=status,
            message=(
                "One-shot baseline failed/rejected infeasible geometry."
                if rejected
                else "One-shot baseline unexpectedly completed infeasible geometry without pre-flight checks!"
            ),
        )
        return BenchmarkRunResult(
            prompt_id=pid,
            title=title,
            part_family=part_family,
            complexity=complexity,
            execution_readiness=readiness,
            execution_status=status,
            validation_passed=rejected,
            retry_count=0,
            duration_seconds=elapsed,
            agent_state=dict(state),
            validation_report=ValidationReport(
                passed=rejected,
                rules=[rule],
                errors=[] if rejected else [rule.message],
            ).to_dict(),
            export_info=dict(final_output.get("export", {})),
            notes=rule.message,
        )

    if status != "completed":
        err_msg = str(state.get("error") or "One-shot execution failed.")
        return BenchmarkRunResult(
            prompt_id=pid,
            title=title,
            part_family=part_family,
            complexity=complexity,
            execution_readiness=readiness,
            execution_status="failed",
            validation_passed=False,
            retry_count=0,
            duration_seconds=elapsed,
            agent_state=dict(state),
            validation_report=ValidationReport(
                passed=False,
                rules=[RuleResult(rule_name="oneshot_execution", passed=False, message=err_msg)],
                errors=[err_msg],
            ).to_dict(),
            export_info=dict(final_output.get("export", {})),
            notes=err_msg,
        )

    report = ValidationEngine().validate(
        final_output.get("brep"),
        expected_outcome,
        check_hole_geometries=(part_family != "l_bracket"),
    )
    return BenchmarkRunResult(
        prompt_id=pid,
        title=title,
        part_family=part_family,
        complexity=complexity,
        execution_readiness=readiness,
        execution_status=status,
        validation_passed=report.passed,
        retry_count=0,
        duration_seconds=elapsed,
        agent_state=dict(state),
        validation_report=report.to_dict(),
        export_info=dict(final_output.get("export", {})),
    )


def _summarize_runs(runs: List[BenchmarkRunResult]) -> Dict[str, Any]:
    executed = [r for r in runs if r.execution_status != "pending_phase5"]
    completed = [r for r in executed if r.execution_status == "completed"]
    validated = [r for r in executed if r.validation_passed]
    retries = [r.retry_count for r in executed]
    durations = [r.duration_seconds for r in executed]

    error_taxonomy: Dict[str, int] = {}
    for r in executed:
        state = r.agent_state
        refl = state.get("reflection", {})
        feas_errors = state.get("feasibility", {}).get("errors", [])
        err_msg = (
            refl.get("last_error_message")
            or (feas_errors[0] if feas_errors else None)
            or state.get("error")
        )
        if err_msg:
            cat = categorize_error(
                err_msg,
                refl.get("last_error_code"),
                refl.get("last_error_tool"),
            )
            error_taxonomy[cat] = error_taxonomy.get(cat, 0) + 1

    n = len(executed)
    return {
        "executed_count": n,
        "execution_success_count": len(completed),
        "validation_pass_count": len(validated),
        "validation_pass_rate_pct": round((len(validated) / n) * 100.0, 2) if n else 0.0,
        "total_retries": sum(retries),
        "avg_retries": round(sum(retries) / n, 3) if n else 0.0,
        "avg_duration_s": round(sum(durations) / n, 4) if n else 0.0,
        "error_taxonomy": error_taxonomy,
    }


def run_comparative_evaluation(
    prompts: Optional[List[Dict[str, Any]]] = None,
    endpoint_url: str = "mock",
    include_pending: bool = True,
) -> Dict[str, Any]:
    """Run closed-loop CADPilotAgent vs one-shot baseline across benchmark prompts."""
    if prompts is None:
        prompts = load_prompts() if include_pending else load_prompts(execution_readiness="ready")

    agent_runs: List[BenchmarkRunResult] = []
    baseline_runs: List[BenchmarkRunResult] = []

    for entry in prompts:
        if not include_pending and entry.get("execution_readiness") == "phase5_pending":
            continue
        agent_runs.append(run_benchmark_prompt(entry, endpoint_url=endpoint_url, force_execute=include_pending))
        baseline_runs.append(run_oneshot_baseline_prompt(entry, endpoint_url=endpoint_url, force_execute=include_pending))

    bridge_metrics: Dict[str, Any] = {}
    try:
        resp = CADPilotClient(endpoint_url=endpoint_url).call("get_metrics")
        if "result" in resp:
            bridge_metrics = resp["result"].get("metrics", {})
    except Exception:
        bridge_metrics = {}

    return {
        "cadpilot_agent": _summarize_runs(agent_runs),
        "oneshot_baseline": _summarize_runs(baseline_runs),
        "agent_results": [r.to_dict() for r in agent_runs],
        "baseline_results": [r.to_dict() for r in baseline_runs],
        "bridge_metrics": bridge_metrics,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="CADPilot Comparative Benchmark Evaluation")
    parser.add_argument("--url", choices=("mock",), default="mock", help="Offline mock evaluation")
    parser.add_argument("--output", default=None, help="Optional path to write JSON report")
    args = parser.parse_args()

    summary = run_comparative_evaluation(endpoint_url=args.url)
    print(json.dumps({"cadpilot_agent": summary["cadpilot_agent"], "oneshot_baseline": summary["oneshot_baseline"]}, indent=2))
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2)
        print(f"Saved full evaluation report to {args.output}")


if __name__ == "__main__":
    main()
