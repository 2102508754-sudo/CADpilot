# AI SYSTEM CONTEXT & DEVELOPER GUIDE: CADPILOT FUSION BRIDGE & AGENT CORE

> **Purpose of this document:** Quick reference for any AI assistant or LLM inspecting this codebase. Reading this file replaces the need to scan all source files across the repository.

---

## 1. Project High-Level Summary
* **Project Name:** CADPilot (Agentic AI Natural-Language-to-3D CAD Modelling).
* **Course Submission:** Nov 27, 2026 (Simulated current date: Nov 11, 2026).
* **Current Status:** 
  * ✅ **Jaidev's Bridge Part Complete End-to-End (Code & Mock Verified):** All 9 JSON-RPC methods (`ping`, `reset_design`, `create_sketch` w/ `polygon`, `extrude_profile`, `cut_hole` w/ `face` resolution, `apply_fillet`, `inspect_brep`, `export_cad`, `get_metrics`), centralized `units.py` (`mm`/`cm`, `deg`/`rad`, `cm²`/`mm²`, `cm³`/`mm³`), structured `errors.py` (`NoActiveDesignError`, `GeometryError`, `InvalidParamsError`, `EntityNotFoundError`), `CADPilotServer` timeout/validation guards, `MockBridgeHTTPHandler` (`join` & L-bracket support), `CADPilotClient`, and 16 bridge unit tests are complete and passing.
  * ✅ **Abhijit's Agent Core Merged:** All 5 LangGraph nodes merged and passing 11 unit tests on Mock Bridge.
  * ⚠️ **Live Fusion 360 Verification:** Fusion 360 is not installed on this machine; live `adsk` execution must be run on a machine with Fusion 360 via `scripts/install_addin.py`.
  * ✅ **Bibhukesh's Validation, Benchmark & UI Suite Complete (Mock Verified):** 30-prompt benchmark dataset (`benchmarks/prompts_1_15.json`, `prompts_16_30.json`, `loader.py`), modular `ValidationEngine` (`validation/rules.py` — volume, hole count, bounding box, hole center/diameter geometry, edge clearance), comparative evaluation & one-shot baseline harness (`validation/evaluation.py`), Streamlit dashboard (`ui/app.py`, `ui/wireframe.py`), and 38 benchmark/validation/UI/error-injection/integration tests are complete and passing.
* **Team & Ownership:**
  * **Jaidev Basandrai (Fusion Bridge):** Autodesk Fusion 360 Add-in, `adsk` tool wrappers, main-thread `CustomEvent` synchronization, unit translation, mock bridge server, CAD export.
  * **Abhijit Saha (Agent Core - MERGED):** LangGraph state machine, Natural Language Spec Extractor, Feasibility Checker, CAD Sequence Planner, Tool Execution Node, closed-loop self-correction reasoning.
  * **Bibhukesh Medhi (Validation, Reflection & UI):** B-Rep validation metrics (`inspect_brep`), geometric checking algorithms (bounding box, volume, hole count, edge clearance), 30-prompt evaluation suite, one-shot LLM baseline comparison, Streamlit front-end.
* **Key Goal:** Enable autonomous multi-step CAD modeling (mounting plates, L-brackets, standoffs) from natural language by executing tool calls, observing kernel feedback (bounding boxes, B-Rep topology), and self-correcting via structured error hints.

---

## 2. Non-Negotiable Invariants & Conventions

1. **Fusion Main-Thread Rule:**
   * Autodesk Fusion's C++ modeling kernel (Autodesk ShapeManager / ASM) is strictly single-threaded.
   * `adsk.fusion.*` APIs **CANNOT** be called from a background HTTP worker thread (will raise `RuntimeError: 2 : InternalValidationError` or crash Fusion).
   * **Pattern:** Background `ThreadingHTTPServer` accepts JSON-RPC POST $\rightarrow$ registers correlation ID with `threading.Event()` $\rightarrow$ fires `app.fireCustomEvent("CADPilotBridge_MainThreadEvent", correlation_id)` $\rightarrow$ Fusion's main UI thread catches event via `adsk.core.CustomEventHandler` $\rightarrow$ `ToolDispatcher.dispatch()` executes tool on main thread $\rightarrow$ result stored $\rightarrow$ `threading.Event.set()` signals background thread $\rightarrow$ HTTP 200 response returned.

2. **Unit Standard:**
   * **Fusion Internal:** Centimetres (`cm`), Radians (`rad`).
   * **Agent / API Interface:** Millimetres (`mm`), Degrees (`deg`).
   * **Conversion Rule:** Conversions happen **ONLY** inside `addin/core/units.py`. Never inline `* 10` or `/ 10` elsewhere.

3. **Zero-Dependency Policy:**
   * Fusion's bundled Python interpreter is difficult to install packages into.
   * **Never introduce `fastapi`, `uvicorn`, `requests`, `pydantic` into the add-in.**
   * Use strictly Python standard library: `http.server`, `urllib.request`, `json`, `threading`, `uuid`.
   * For the agent, `agent/graph.py` supports native `LangGraph` if installed, and automatically falls back to `StandaloneCADStateMachine` (pure Python stdlib) with identical execution semantics.

4. **Structured Error Feedback (Self-Correction Loop):**
   * Raw stack traces are never returned to the agent.
   * All failures are converted to JSON-RPC errors with a structured `error.data.hint` field (e.g. telling the agent that a 10mm fillet exceeds a 4mm plate thickness and recommending `<= 1.6mm`).
   * The agent's reflection node (`agent/nodes/reflection.py`) parses `error.data.hint` to self-correct within $\le 3$ retries.

---

## 3. Repository Map & Component Directory

```
.
├── AI_CONTEXT.md               # [THIS FILE] AI orientation and operational guide (in .gitignore)
├── README.md                   # Human developer quickstart, milestones, and daily schedule
├── docs/
│   ├── JSON_RPC_CONTRACT.md    # Complete JSON-RPC 2.0 schema, methods, params, errors
│   └── ARCHITECTURE.md         # Detailed threading diagrams, unit isolation, viva answers
├── agent/                      # [MERGED] LangGraph Agent Core (Abhijit Saha)
│   ├── state.py                # TypedDict schemas: CADState, TaskSpec, CADPlan, StepResult
│   ├── prompts.py              # System prompts & extraction templates
│   ├── graph.py                # LangGraph StateGraph & StandaloneCADStateMachine fallback
│   ├── agent.py                # High-level CADPilotAgent class & CLI runner
│   └── nodes/
│       ├── spec_extractor.py   # Node 1: Natural Language Spec Extractor (regex/heuristic/LLM)
│       ├── feasibility_checker.py # Node 2: Pre-flight geometry rules & conflict detection
│       ├── planner.py          # Node 3: CAD Sequence Planner (generates contract tool calls)
│       ├── executor.py         # Node 4: Tool Execution Node (calls CADPilotClient)
│       └── reflection.py       # Node 5: Closed-Loop Self-Correction & retry reasoning
├── addin/                      # Fusion 360 Add-In package (can be symlinked to Fusion AddIns)
│   ├── CADPilotBridge.manifest # Fusion manifest (id, author, version)
│   ├── CADPilotBridge.py       # Add-in entrypoint (run/stop, CustomEventHandler)
│   └── core/
│       ├── units.py            # mm <-> cm, deg <-> rad, bounding box conversions
│       ├── errors.py           # BridgeError hierarchy, code constants, hint generator
│       ├── server.py           # ThreadingHTTPServer daemon with thread-safe wait/notify
│       ├── dispatcher.py       # Tool registry and execution router
│       └── tools/              # Native adsk API wrappers
│           ├── system.py       # ping, reset_design
│           ├── sketch.py       # create_sketch (rectangles, circles, plane selection)
│           ├── features.py     # extrude_profile, cut_hole, apply_fillet
│           ├── export.py       # export_cad (STEP, STL, F3D)
│           └── inspect.py      # inspect_brep (volume, surface area, holes, faces)
├── mock/
│   ├── mock_bridge.py          # Standalone HTTP JSON-RPC server with simulated CAD state
│   └── canned_responses.py     # Geometry fixtures for NEMA 17, L-brackets, etc.
├── benchmarks/                   # [MERGED] 30-Prompt Benchmark Dataset (Bibhukesh Medhi)
│   ├── loader.py                 # Prompt loading, filtering & schema validation
│   ├── prompts_1_15.json         # Prompts 1-15 (mounting plates, flanges, L-brackets pt 1)
│   └── prompts_16_30.json        # Prompts 16-30 (L-brackets pt 2, standoffs, stress cases)
├── validation/                   # [MERGED] Validation & Evaluation Harness (Bibhukesh Medhi)
│   ├── rules.py                  # Volume, hole count/geometry, bbox, edge clearance rules
│   ├── benchmark_runner.py       # End-to-end agent + ValidationEngine runner
│   └── evaluation.py             # Error taxonomy, one-shot baseline & comparative eval CLI
├── ui/                           # [MERGED] Streamlit Benchmark Console (Bibhukesh Medhi)
│   ├── app.py                    # Interactive dashboard (`streamlit run ui/app.py`)
│   └── wireframe.py              # SVG wireframe preview & table formatting helpers
├── client/
│   └── test_client.py          # CADPilotClient library & CLI (with automatic mock fallback)
├── tests/
│   ├── test_agent.py           # 11 unit tests for Agent Core
│   ├── test_benchmarks.py      # 6 tests for 30-prompt dataset & spec alignment
│   ├── test_error_injection.py # 5 error-injection, taxonomy & baseline tests
│   ├── test_fillet_export_integration.py # 9 fillet & export integration tests
│   ├── test_mock_bridge.py     # 16 direct unit tests verifying contract compliance
│   ├── test_nema17_integration.py # 3 full NEMA 17 end-to-end integration tests
│   ├── test_ui_helpers.py      # 5 Streamlit UI wireframe & syntax tests
│   └── test_validation.py      # 10 ValidationEngine & benchmark runner tests
├── requirements.txt            # UI dependencies (`streamlit>=1.32.0`)
└── scripts/
    └── install_addin.py        # Symlinks `addin/` into Autodesk Fusion's AddIns folder
```

---

## 4. Agent Core & LangGraph State Machine Architecture

### Topology & Control Flow
```
  [START]
     │
     ▼
  [spec_extractor]  (Node 1: Extract dimensions, hole patterns, fillets from text)
     │
     ▼
  [feasibility_checker] (Node 2: Pre-flight geometric sanity checks)
     │
     ├──(infeasible)────────────────────────┐
     │                                      ▼
     ▼ (feasible)                      [reflector] (Node 5: Diagnose & self-correct)
  [planner]         (Node 3: Plan CAD steps) ▲      │
     │                                       │      ├──(retries left <= 3)──┐
     ▼                                       │      │                       │
  [tool_executor]   (Node 4: Dispatch tools) ┘      ▼ (retries exhausted)   │
     │                                          [END (failed)]              │
     ├──(bridge error: -32002)──────────────────────────────────────────────┘
     │
     ▼ (success & export)
  [END (completed)]
```

### Key State Fields (`agent/state.py`):
* `prompt` (str): Raw user prompt.
* `spec` (`TaskSpec`): Normalized dictionary with `part_type`, `dimensions`, `holes`, `fillets`, `export_format`, `export_path`.
* `plan` (`CADPlan`): List of ordered `CADStep`s with `tool_name` and `params`.
* `step_results` (`List[StepResult]`): Success/failure history with returned bounding boxes and entity tokens.
* `retries_left` (int): Number of remaining reflection retries (default: 3).
* `status` (str): `"spec_extraction"`, `"feasibility_check"`, `"planning"`, `"executing"`, `"reflecting"`, `"completed"`, or `"failed"`.

---

## 5. Exposed JSON-RPC Tools Quick Reference

All endpoints accept HTTP POST `http://127.0.0.1:9090/` with payload `{"jsonrpc": "2.0", "method": "<name>", "params": {...}, "id": <int>}`:

| Method | Key Params | Returns |
|---|---|---|
| `ping` | `{}` | `{"status": "ok", "fusion_version": "...", "bridge_mode": "fusion"\|"mock"}` |
| `reset_design` | `{"save_existing": bool}` | `{"status": "success", "message": "..."}` |
| `create_sketch` | `{"plane": "xy"\|"xz"\|"yz"\|"top"\|face_id, "shapes": [...]}` (supports `rectangle`, `circle`, `polygon`) | `{"sketch_id": "...", "profiles": [...], "bounding_box": {...}}` |
| `extrude_profile` | `{"profile_id": "...", "distance": float, "operation": "new_body"\|"join"\|"cut"}` | `{"feature_id": "...", "body_ids": [...], "bounding_box": {...}}` |
| `cut_hole` | `{"face": "xy"\|"xz"\|"yz"\|"top"\|face_id, "position": [x, y], "diameter": float, "depth": float\|"through"}` | `{"feature_id": "...", "hole_count": int, "bounding_box": {...}}` |
| `apply_fillet` | `{"target": "all_vertical_edges"\|"all_horizontal_edges"\|"all_edges"\|edge_id, "radius": float}` | `{"feature_id": "...", "radius_mm": float, "edges_filleted": int}` |
| `inspect_brep` | `{"target_body": "all"\|body_id}` | `{"body_count": int, "bodies": [{"volume_mm3": ..., "cylindrical_features": [...]}]}` |
| `export_cad` | `{"format": "step"\|"stl"\|"f3d", "output_path": str}` | `{"format": "...", "output_path": "...", "file_size_bytes": int}` |
| `get_metrics` | `{}` | `{"status": "success", "metrics": {"<tool>": {"calls": int, "errors": int, "avg_time_ms": float}}}` |

---

## 6. Development & Testing Commands

```bash
# 1. Run all 65 automated unit & integration tests
python3 -m unittest discover -s tests -v

# 2. Run the Streamlit Benchmark & Validation Console
streamlit run ui/app.py

# 3. Run the comparative evaluation harness (CADPilot Closed-Loop vs One-Shot Baseline)
python3 -m validation.evaluation --url mock

# 2. Run the Autonomous CADPilot Agent (on Mock Bridge or live Fusion)
python3 -m agent.agent --url mock
python3 -m agent.agent "Create a 42.3mm NEMA 17 mount plate with 4mm thickness, 22mm center hole, and 4x M3 holes spaced 31mm apart with 2mm fillets, export to /tmp/nema17_plate.step" --url mock

# 3. Test standalone client CLI
python3 client/test_client.py --url mock nema17
python3 client/test_client.py --url mock lbracket
python3 client/test_client.py --url mock test-error
python3 client/test_client.py --url mock metrics

# 4. Start standalone mock bridge server for external consumers (e.g. UI or external agent)
python3 mock/mock_bridge.py --port 9090

# 5. Install add-in into Autodesk Fusion 360
python3 scripts/install_addin.py
```

---

## 7. How Teammates Integrate with this Repository

1. **Abhijit Saha (Agent Core):**
   * Code is merged into `agent/`.
   * Directly uses `client.CADPilotClient(endpoint_url=...)` inside `agent/nodes/executor.py`.
2. **Bibhukesh Medhi (Validation, Benchmark & UI - MERGED):**
   * `benchmarks/` provides 30 structured engineering prompts (`BM-001`–`BM-030`) with `expected_outcome` ground truth.
   * `validation/rules.py` exposes `ValidationEngine` (volume, hole count, bounding box, hole center/diameter geometry, edge clearance).
   * `validation/benchmark_runner.py` & `validation/evaluation.py` wrap `CADPilotAgent` and one-shot baseline runs, track retry budgets ($\le 3$) and error taxonomy, and query `get_metrics()`.
   * `ui/app.py` provides the interactive Streamlit dashboard with SVG wireframe preview, step-by-step progress monitor, reflection/retry logs, and baseline comparison.
