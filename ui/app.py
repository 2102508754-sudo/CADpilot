"""Streamlit entry point for n8n CAD generation."""

import os
import sys

# Ensure repository root is importable when launched via `streamlit run ui/app.py`
_repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _repo_root not in sys.path:
    sys.path.insert(0, _repo_root)

import streamlit as st

from agent.n8n_client import DEFAULT_WEBHOOK, submit_prompt
from benchmarks.loader import load_prompts
from ui.wireframe import format_prompt_label


def render_n8n_generation() -> None:
    st.title("Generate CAD with n8n")
    st.caption("The running CADPilot backend determines whether the export uses Fusion or the mock bridge.")
    webhook = st.text_input("n8n webhook URL", value=DEFAULT_WEBHOOK)
    benchmarks = {format_prompt_label(entry): entry["prompt"] for entry in load_prompts()}
    custom_option = "Custom prompt"
    selection = st.selectbox("Model to generate", [*benchmarks, custom_option])
    with st.form("n8n_generation"):
        if selection == custom_option:
            prompt = st.text_area("CAD prompt", height=110)
        else:
            prompt = benchmarks[selection]
            st.text_area("CAD prompt", value=prompt, height=110, disabled=True)
        st.caption("For Fusion runs, use a disposable design. Generation resets the active design.")
        submitted = st.form_submit_button("Generate model", type="primary")
    if submitted:
        st.session_state.pop("n8n_result", None)
        if not prompt.strip() or not webhook.strip():
            st.error("Enter a prompt and a webhook URL.")
            return
        try:
            with st.spinner("Running CADPilot in n8n…"):
                st.session_state["n8n_result"] = submit_prompt(prompt.strip(), webhook.strip())
        except (OSError, ValueError) as exc:
            st.error(f"Could not read the n8n webhook response: {exc}")
            return

    saved = st.session_state.get("n8n_result")
    if saved is None:
        return
    status, result = saved
    if status == 200 and result.get("status") == "completed":
        st.success(f"Generation completed using the {result.get('bridge_mode', 'unknown')} bridge.")
        export = result.get("export") or {}
        if export.get("output_path"):
            st.code(export["output_path"], language=None)
        if result.get("bridge_mode") == "mock":
            st.caption("Mock mode writes a placeholder STEP file.")
    else:
        message = result.get("error") or result.get("message") or "Workflow did not complete."
        st.error(f"HTTP {status} · {message}")
    extraction = result.get("extraction") or {}
    if extraction.get("provider") == "gemini":
        st.caption(f"Prompt extracted by Gemini · {extraction['model']}")
    elif extraction.get("provider") == "rules":
        st.caption("Prompt extracted by offline rules.")
    if result.get("validation"):
        with st.expander("Geometry validation", expanded=True):
            st.json(result["validation"])
    with st.expander("Webhook response"):
        st.json(result)
    st.caption("Open the CADPilot workflow’s Executions tab in n8n to inspect each stage.")


def main() -> None:
    st.set_page_config(page_title="CADPilot", page_icon="📐", layout="wide")
    render_n8n_generation()


if __name__ == "__main__":
    main()
