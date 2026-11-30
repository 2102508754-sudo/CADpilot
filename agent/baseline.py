"""One-Shot LLM Baseline & Comparative Evaluation Harness.

Implements Abhijit Saha's Phase 6 deliverables (Nov 23 - Nov 24):
1. One-Shot LLM Baseline execution (generating direct tool calls without pre-flight checks or reflection).
2. Comparative Evaluation compiling Success Rate, Fatal Error Rate, and Human Interventions.
"""

import time
from typing import Dict, Any, List, Optional
from agent.state import TaskSpec, create_initial_cad_state, CADState
from agent.nodes.spec_extractor import extract_spec_from_text
from agent.nodes.planner import generate_cad_plan
from agent.nodes.executor import execute_plan_steps
from agent.agent import CADPilotAgent
from client.test_client import CADPilotClient


class OneShotBaseline:
    """Executes CAD generation in open-loop one-shot mode.

    Generates tool calls directly from prompt without:
    1. Pre-flight Feasibility Checking (blind execution of contradictions).
    2. Closed-Loop Reflection / Error Hint recovery.
    """

    def __init__(self, endpoint_url: str = "mock"):
        self.endpoint_url = endpoint_url
        self.client = CADPilotClient(endpoint_url=endpoint_url)

    def run(self, prompt: str) -> CADState:
        """Executes one-shot open-loop CAD pipeline."""
        state = create_initial_cad_state(prompt)
        try:
            # 1. Spec Extraction
            spec = extract_spec_from_text(prompt)
            state["spec"] = spec.to_dict()

            # 2. Plan Generation (no pre-flight feasibility filtering)
            plan = generate_cad_plan(spec)
            state["plan"] = plan.to_dict()

            # 3. Direct Execution (fails immediately on first error without reflection)
            state = execute_plan_steps(state, client=self.client, endpoint_url=self.endpoint_url)
        except Exception as e:
            state["status"] = "failed"
            state["error"] = f"One-shot baseline exception: {str(e)}"

        return state


def run_comparative_benchmark(
    prompts: List[Dict[str, Any]],
    endpoint_url: str = "mock"
) -> Dict[str, Any]:
    """Runs comparative evaluation between CADPilot Agent and One-Shot Baseline.

    Computes:
    - Success Rate (%)
    - Fatal Error Rate (%)
    - Automated Self-Corrections
    - Mean Execution Time (s)
    """
    total = len(prompts)
    agent = CADPilotAgent(endpoint_url=endpoint_url, verbose=False)
    baseline = OneShotBaseline(endpoint_url=endpoint_url)

    agent_success = 0
    agent_retries = 0
    agent_time = 0.0

    baseline_success = 0
    baseline_time = 0.0

    results = []

    for item in prompts:
        prompt_text = item.get("prompt", "")
        pid = item.get("id", "PROMPT")

        # 1. Run CADPilot Closed-Loop Agent
        t0 = time.perf_counter()
        agent_state = agent.run(prompt_text)
        t_agent = time.perf_counter() - t0
        agent_time += t_agent

        a_pass = agent_state.get("status") == "completed"
        if a_pass:
            agent_success += 1
        agent_retries += agent_state.get("reflection", {}).get("retry_count", 0)

        # 2. Run One-Shot Baseline
        t0 = time.perf_counter()
        base_state = baseline.run(prompt_text)
        t_base = time.perf_counter() - t0
        baseline_time += t_base

        b_pass = base_state.get("status") == "completed"
        if b_pass:
            baseline_success += 1

        results.append({
            "id": pid,
            "agent_status": agent_state.get("status"),
            "agent_retries": agent_state.get("reflection", {}).get("retry_count", 0),
            "baseline_status": base_state.get("status"),
            "agent_duration_s": round(t_agent, 4),
            "baseline_duration_s": round(t_base, 4)
        })

    agent_rate = (agent_success / total * 100.0) if total > 0 else 0.0
    baseline_rate = (baseline_success / total * 100.0) if total > 0 else 0.0

    return {
        "total_prompts": total,
        "cadpilot_agent": {
            "success_count": agent_success,
            "success_rate_pct": round(agent_rate, 2),
            "fatal_error_rate_pct": round(100.0 - agent_rate, 2),
            "automated_self_corrections": agent_retries,
            "average_duration_s": round(agent_time / max(1, total), 4)
        },
        "oneshot_baseline": {
            "success_count": baseline_success,
            "success_rate_pct": round(baseline_rate, 2),
            "fatal_error_rate_pct": round(100.0 - baseline_rate, 2),
            "automated_self_corrections": 0,
            "average_duration_s": round(baseline_time / max(1, total), 4)
        },
        "delta": {
            "success_rate_gain_pct": round(agent_rate - baseline_rate, 2),
            "fatal_error_reduction_pct": round((100.0 - baseline_rate) - (100.0 - agent_rate), 2)
        },
        "details": results
    }


if __name__ == "__main__":
    from benchmarks.loader import load_prompts
    all_prompts = load_prompts()
    summary = run_comparative_benchmark(all_prompts[:5], endpoint_url="mock")
    import json
    print(json.dumps(summary, indent=2))
