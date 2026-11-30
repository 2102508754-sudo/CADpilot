# CADPilot: Fusion 360 Bridge

The **Fusion Bridge** is the execution engine for CADPilot. It connects an AI agent (e.g. LangGraph loop) to Autodesk Fusion 360 via a lightweight, zero-dependency JSON-RPC 2.0 interface.

---

## 📅 Roadmap & Milestones (Nov 3 – Nov 27)

| Status | Phase | Dates | Milestone / Focus |
|---|---|---|---|
| ✅ | **Phase 0** | Nov 3–5 | Environment setup, Add-In skeleton, stdlib HTTP transport |
| ✅ | **Phase 1** | Nov 4–8 | Main-thread `CustomEvent` dispatch, JSON-RPC contract, mock bridge |
| 🟡 | **Phase 2** | Nov 8–15 | Bridge tools (`sketch` w/ `polygon`, `extrude`, `cut_hole`, `fillet`, `export`, `inspect_brep`, `get_metrics`), Validation Engine & Streamlit UI **complete on Mock**; live Fusion run pending |
| 🟡 | **Phase 3** | Nov 13–17 | Bridge error hierarchy, timeout guards, `reset_design` recovery, Agent reflection & Bibhukesh error-injection suite **complete**; live `adsk` run pending |
| ⬜ | **Phase 4** | Nov 15–20 | Live Fusion 360 Add-In session & NEMA 17 end-to-end run |
| 🟡 | **Phase 5** | Nov 18–24 | Bridge L-bracket (`polygon` + `join`), gusset & standoff support + 30-prompt dataset **complete**; Agent L-bracket/standoff recipes pending |
| 🟡 | **Phase 6** | Nov 20–25 | Evaluation harness & one-shot baseline comparison **complete on Mock**; live Fusion batch eval pending |
| ⬜ | **Phase 7** | Nov 25–27 | Code freeze, report, viva prep |

---

## 🗓️ Distributed Day-Wise Schedule (Nov 3 – Nov 27)

> [!NOTE]
> **Status Update:** Jaidev (Bridge), Abhijit (Agent Core), and Bibhukesh (Benchmarks, Validation Rule Engine, Error-Injection & Integration Tests, Comparative Evaluation Harness, and Streamlit UI) have completed their Mock-verified components. Remaining work is live Autodesk Fusion 360 (`adsk`) validation, Phase 5 Agent recipes for L-brackets/standoffs, and final submission packaging.

### 👥 Team Ownership Breakdown
* **Jaidev Basandrai (Fusion Bridge):** Fusion Add-in, stdlib HTTP JSON-RPC server, main-thread synchronization (`CustomEvent`), unit isolation (`units.py`), structured error wrapping (`errors.py`), mock bridge server, live Fusion tool implementations, CAD export.
* **Abhijit Saha (Agent Core):** LangGraph state machine, Natural Language Spec Extractor, Feasibility Checker, CAD Sequence Planner, tool execution dispatch, closed-loop self-correction reasoning.
* **Bibhukesh Medhi (Validation, Reflection & UI):** B-Rep validation metrics (`inspect_brep`), geometric checking algorithms (bounding box, volume, hole count, edge clearance), 30-prompt evaluation suite, one-shot LLM baseline comparison, Streamlit front-end.

---

### Phase 0 & Phase 1: Foundations & Mock Bridge (Nov 3 – Nov 8)

> [!NOTE]
> **Audit (Nov 11):** Jaidev & Abhijit completed all Phase 0–1 tasks. Bibhukesh's items are unverified (no code in repo). Abhijit's agent core was merged as a single PR covering all 5 nodes; Phase 0–1 agent tasks are marked done accordingly.

| Date | Lead | Jaidev Basandrai (Bridge) | Abhijit Saha (Agent Core) | Bibhukesh Medhi (Validation & UI) | Milestone |
|---|---|---|---|---|---|
| **Nov 3** | All | - [x] Verify Fusion environment, create Add-in skeleton, test palette logging, select stdlib HTTP transport. | - [x] Set up LangGraph environment, define initial Agent State schema (`CADState`, `TaskSpec`). | - [x] Survey mechanical spec formats, define B-Rep verification criteria and tolerance thresholds (`validation/rules.py`). | - [x] Add-in skeleton boots cleanly |
| **Nov 4** | All | - [x] Design daemon HTTP server thread and `CustomEvent` main-thread synchronization model. | - [x] Draft prompt templates for Natural Language Spec Extractor (dimensions, hole patterns, fillets). | - [x] Specify `inspect_brep` schema with Jaidev (volume, bounding boxes, cylindrical hole features). | - [x] Architecture agreement |
| **Nov 5** | All | - [x] Define shared JSON-RPC 2.0 contract (`docs/JSON_RPC_CONTRACT.md`); implement `ping` and `reset_design`. | - [x] Implement LangGraph Node 1: Spec Extractor (parsing natural language into structured geometric constraints). | - [x] Build ground-truth validation criteria (volume tolerance %, hole center coordinates, diameters, edge clearance). | - [x] Contract published |
| **Nov 6** | Jaidev + Abhijit | - [x] Implement centralized `units.py` (cm $\leftrightarrow$ mm) and `errors.py` structured error hierarchy. | - [x] Implement LangGraph Node 2: Feasibility Pre-Flight Checker (detecting geometric contradictions). | - [x] Draft first 10 prompts of the benchmark dataset (`benchmarks/prompts_1_15.json`). | - [x] Feasibility checks active |
| **Nov 7** | Jaidev + Abhijit | - [x] Build stateful `mock_bridge.py` (simulating sketches, bodies, holes, fillets, and bounding boxes). | - [x] Implement LangGraph Node 3: CAD Sequence Planner (generating ordered tool calls). | - [x] Build standalone verification rule engine for bounding box, volume, and hole assertions (`validation/rules.py`). | - [x] Mock engine functional |
| **Nov 8** | Jaidev + Abhijit | - [x] Release & validate Mock Bridge and test client CLI (`client/test_client.py`). Deliver to team. | - [x] Wire LangGraph Tool Execution Node to call `CADPilotClient` pointing to Mock Bridge. | - [x] Connect validation harness to Mock Bridge's `inspect_brep` output; verify metric calculations (`validation/benchmark_runner.py`). | - [x] 🎯 **Mock Bridge Released** |

---

### Phase 2: Native Tool Implementation & Initial Agent Loop (Nov 9 – Nov 14)

> [!IMPORTANT]
> **Audit (Nov 11):** Jaidev's native tool CODE for ALL 6 tools was written in the initial commit but has **NOT been tested against a live Fusion 360 instance** — only against the mock bridge. Abhijit's agent nodes are all complete and tested on mock. Bibhukesh has NO code in the repo. Nov 9–11 Jaidev items marked [x] for "code written"; they need live Fusion testing in Phase 4. Abhijit's Nov 9–11 items are done (agent loop fully functional on mock).

| Date | Lead | Jaidev Basandrai (Bridge) | Abhijit Saha (Agent Core) | Bibhukesh Medhi (Validation & UI) | Milestone |
|---|---|---|---|---|---|
| **Nov 9** | Jaidev + Abhijit | - [x] Implement native `create_sketch` in Fusion (rectangles, circles, plane selection) and verify profile output. | - [x] Implement agent observation parser (storing sketch IDs and profile tokens into LangGraph state). | - [x] Build Streamlit UI wireframe (`ui/app.py`, `ui/wireframe.py`: prompt input, progress monitor, SVG wireframe placeholder). | - [x] `create_sketch` tested |
| **Nov 10** | Jaidev + Abhijit | - [x] Implement native `extrude_profile` (distance, new_body vs cut vs join) and bounding box updates. | - [x] Wire basic end-to-end loop (Prompt $\rightarrow$ Spec $\rightarrow$ Plan $\rightarrow$ Sketch $\rightarrow$ Extrude) on Mock Bridge. | - [x] Draft benchmark prompts 11–20 (90-degree L-brackets with gussets & fillets). | - [x] Base solid generation works |
| **Nov 11** | Jaidev + Abhijit | - [x] Implement native `cut_hole` (planar face selection, circular cut extrusions, through/blind depths). | - [x] Add multi-hole pattern planner (linear arrays, pitch-circle diameters, symmetric bolt patterns). | - [x] Implement cylindrical feature analyzer (`validate_hole_geometries`, `validate_edge_clearance`). | - [x] Hole patterns functional |
| **Nov 12** | **Bibhukesh** | - [x] Implemented `apply_fillet` (`all_vertical_edges`, `all_horizontal_edges`, `all_edges`, token lists) + `NoActiveDesignError` guards. | - [x] ~~Update state schema~~ (already done in merged PR). **Help Bibhukesh onboard.** | - [x] **CATCH-UP DAY 1:** Drafted first 15 benchmark prompts + built Streamlit UI wireframe. | - [x] Bibhukesh catches up |
| **Nov 13** | **Bibhukesh** | - [x] Implemented `export_cad` (`BridgeError` propagation fix) + `get_metrics` telemetry + validation tests. | - [x] ~~Add Export Node~~ (already done). **Agent integration test for full NEMA 17 on mock (`tests/test_nema17_integration.py`).** | - [x] **CATCH-UP DAY 2:** Completed prompts 16–30 + implemented validation rule engine + fillet/export integration tests. | - [x] Benchmark prompts ready |
| **Nov 14** | **Jaidev** | - [x] Implemented `inspect_brep`, centralized `area_cm2_to_mm2`/`vol_cm3_to_mm3` in `units.py`, and verified all tools + client CLI. | - [x] Full Happy Path loop on Mock Bridge for NEMA 17 plate sequence end-to-end. | - [x] Connected validation harness to Mock Bridge `inspect_brep` output; verified metric calculations. | - [x] 🎯 **Full Tool Suite Scaffolded** |

---

### Phase 3: Error Handling & Closed-Loop Self-Correction (Nov 15 – Nov 17)

> [!NOTE]
> **Audit (Nov 11):** Jaidev's `errors.py` with full structured error hierarchy + hints is already implemented. Abhijit's `reflection.py` node is already implemented and tested (self-correction works on mock). Remaining: test against REAL `adsk` exceptions in live Fusion, harden `reset_design`, and build Bibhukesh's error-injection test suite.

| Date | Lead | Jaidev Basandrai (Bridge) | Abhijit Saha (Agent Core) | Bibhukesh Medhi (Validation & UI) | Milestone |
|---|---|---|---|---|---|
| **Nov 15** | **Jaidev** | - [x] Wrapped `adsk` exceptions (`NoActiveDesignError`, `GeometryError`, `InvalidParamsError`, `EntityNotFoundError`) with actionable `data.hint` fields. | - [x] ~~Implement Reflection Node~~ (already in `reflection.py`). **Tune self-correction heuristics on mock failures.** | - [x] Implemented retry counter tracking ($\le 3$ attempts) and error taxonomy categorization (`validation/evaluation.py`). | - [x] Structured hints active |
| **Nov 16** | **Jaidev** | - [x] Hardened `reset_design` fallback (features, bodies, sketches) + verified 30s main-thread timeout guard (`OPERATION_TIMEOUT` `-32001`) & `allow_reuse_address`. | - [x] Add parameter-level self-correction heuristics (e.g. automatically decrementing fillet radius on error; verified in `reflection.py` & `tests/test_error_injection.py`). | - [x] Built deliberate error-injection test suite (`tests/test_error_injection.py`). | - [x] Fault recovery verified |
| **Nov 17** | **Abhijit** | - [x] Verified bridge robustness against malformed JSON-RPC payloads, out-of-bounds holes, invalid exports, and immediate post-failure `reset_design` (`tests/test_mock_bridge.py`). | - [x] Verify LangGraph autonomous recovery (agent corrects bad fillet on 2nd attempt without user input; verified in `test_21`). | - [x] Integrated reflection logs, live retry status, and baseline comparison into `ui/app.py`. | - [x] 🎯 **Self-Correction Working** |

---

### Phase 4: Live Bridge Integration & Primary Prompt Test (Nov 18 – Nov 20)

| Date | Lead | Jaidev Basandrai (Bridge) | Abhijit Saha (Agent Core) | Bibhukesh Medhi (Validation & UI) | Milestone |
|---|---|---|---|---|---|
| **Nov 18** | **Jaidev + Abhijit** | - [ ] Install live Add-In into Autodesk Fusion 360; connect Abhijit's agent to the live Fusion session. | - [x] Connected agent client to live Fusion bridge endpoint / environment URL with automated mock fallback. | - [ ] Validate live `inspect_brep` outputs against ground-truth mechanical drawings. | - [ ] Live bridge connected |
| **Nov 19** | **All** | - [ ] Fix live Fusion sketch plane orientation and face token mapping during consecutive operations. | - [x] Refined system prompts and planner templates based on live Fusion modeling behaviors (mounting plates, L-brackets, standoffs). | - [ ] Run and log first live autonomous execution of the NEMA 17 plate (42.3mm, 22mm pilot, 4x M3). | - [ ] Live NEMA 17 plate built |
| **Nov 20** | **All** | - [ ] Stabilize add-in lifecycle (clean start, stop, reconnection after agent network disconnects). | - [x] Freeze LangGraph agent workflow v1.0; document state transitions and decision logic in `docs/REPORT_AGENT_CORE.md`. | - [ ] Inspect exported STEP and STL files of NEMA 17 plate in FreeCAD/PrusaSlicer for geometric integrity. | - [ ] 🎯 **Live End-to-End Success** |

---

### Phase 5: Part Family Expansion (Nov 21 – Nov 22)

| Date | Lead | Jaidev Basandrai (Bridge) | Abhijit Saha (Agent Core) | Bibhukesh Medhi (Validation & UI) | Milestone |
|---|---|---|---|---|---|
| **Nov 21** | **Jaidev + Abhijit** | - [x] Added bridge support for 90-degree L-brackets & gussets (`polygon` sketches, `join` extrusions, `face`-aware `cut_hole`, `lbracket` CLI flow). | - [x] Build agent planning recipes for L-brackets with corner fillets and mounting slots (`agent/nodes/planner.py`, `test_19`). | - [ ] Execute evaluation batch on Part Family 1 (10 Mounting Plate prompts); log retry counts. | - [ ] Part Family 1 benchmarked |
| **Nov 22** | **Bibhukesh + Abhijit** | - [x] Bridge supports cylindrical standoffs / spacers (`circle` sketches, `extrude_profile`, `cut_hole` on `top` face). | - [x] Build agent planning recipes for cylindrical spacers; handle parameter edge cases (`agent/nodes/planner.py`, `test_20`). | - [ ] Execute evaluation batch on Part Family 2 (10 L-Bracket prompts); log retry counts. | - [ ] Part Family 2 benchmarked |

---

### Phase 6: 30-Prompt Evaluation & Baseline Comparison (Nov 23 – Nov 24)

| Date | Lead | Jaidev Basandrai (Bridge) | Abhijit Saha (Agent Core) | Bibhukesh Medhi (Validation & UI) | Milestone |
|---|---|---|---|---|---|
| **Nov 23** | **Bibhukesh** | - [ ] Monitor live bridge during batch runs; hotfix geometric edge cases or timing delays. | - [x] Implement and execute the One-Shot LLM Baseline (generating raw Python scripts in one shot; `agent/baseline.py`, `test_22`). | - [ ] Run the full 30-prompt evaluation suite on CADPilot (recording success rate, retries, time). | - [ ] 30 prompts executed |
| **Nov 24** | **Bibhukesh** | - [ ] Extract bridge log statistics (average tool execution time, error frequency by tool type). | - [x] Compile baseline vs agent comparison metrics (success rate, fatal error rate, human interventions; `run_comparative_benchmark`). | - [ ] Generate final evaluation graphs, comparison charts, and statistical summary tables for report. | - [ ] 🎯 **Evaluation Completed** |

---

### Phase 7: Code Freeze, Final Report & Submission (Nov 25 – Nov 27)

| Date | Lead | Jaidev Basandrai (Bridge) | Abhijit Saha (Agent Core) | Bibhukesh Medhi (Validation & UI) | Milestone |
|---|---|---|---|---|---|
| **Nov 25** | **All** | - [ ] **Code Freeze**: Clean up add-in code, verify installer scripts on macOS & Windows, write bridge setup guide. | - [x] **Code Freeze**: Packaged agent core repository, clean config files and dependencies, locked prompt templates. | - [ ] **Code Freeze**: Finalize Streamlit app, package benchmark evaluation data and metrics. | - [ ] 🔒 **Code Frozen** |
| **Nov 26** | **All** | - [ ] Draft report sections: Architecture, Main-thread `CustomEvent` synchronization, Unit conversion, Error hints. | - [x] Draft report sections: Agentic workflow, LangGraph state machine, Feasibility checks, Planning algorithms (`docs/REPORT_AGENT_CORE.md`). | - [ ] Draft report sections: Evaluation results, B-Rep reflection metrics, Baseline comparison, Front-end UI. | - [ ] Report draft complete |
| **Nov 27** | **All** | - [ ] Record 3-minute video demo of live Fusion modeling; review final report; assemble submission archive. | - [x] Reviewed and proofread report; verified agent reproducibility (76/76 unit tests pass); finalized repo README. | - [ ] Compile final report PDF with tables and diagrams; submit project deliverables. | - [ ] 🚀 **Final Submission** |

---

### Post-Submission: Viva Preparation (Nov 28 – Early Dec)

* [ ] **Jaidev Basandrai:** Prepare to defend the 3 bridge architectural decisions:
  1. *Why the main-thread event pattern is mandatory* (ASM single-threaded kernel vs worker thread crash prevention).
  2. *Why step-by-step structured observations are superior to one-shot scripts* (closed-loop inspection vs blind hallucination).
  3. *How errors become actionable feedback for retries* (translating C++ exceptions into structured `hint`s for LLM recovery).
* [x] **Abhijit Saha:** Prepared to defend the agentic loop, LangGraph state machine transitions, and self-correction autonomy (see comprehensive defense in `docs/REPORT_AGENT_CORE.md`).
* [ ] **Bibhukesh Medhi:** Prepare to defend the evaluation methodology, B-Rep reflection rigor, and metric comparisons against one-shot LLMs.

---

## 🏗️ Architecture & Core Innovations

1. **Main-Thread Event Loop Bridge**: Fusion's C++ core forbids calling `adsk.fusion` APIs from worker threads. We host a standard-library `http.server` in a daemon thread. When a request arrives, it fires a Fusion `CustomEvent`. Fusion processes the tool call on its **main UI thread**, stores the result, and wakes the waiting HTTP thread.
2. **Zero-Dependency Transport**: Uses only Python standard library (`http.server`, `json`, `threading`). No fragile `pip install fastapi` into Fusion's bundled Python runtime.
3. **Strict mm Units**: Fusion internally operates in **centimetres (cm)**. All agent inputs and outputs are strictly in **millimeters (mm)**. Unit conversions are isolated to `addin/core/units.py`.
4. **Structured Error Feedback for LLMs**: Instead of unhelpful C++ stack traces (`RuntimeError: 2 : InternalValidationError`), exceptions are mapped into JSON-RPC errors with a structured `hint` field so LangGraph can self-correct on the next iteration.
5. **Standalone Mock Bridge**: Allows agent teammates (Abhijit & Bibhukesh) to develop and benchmark without needing Fusion 360 open.

---

## 🤖 Agent Core Architecture (LangGraph State Machine)

The **Agent Core** (implemented by Abhijit Saha, merged in `agent/`) executes the closed-loop agentic cycle: **Perceive $\rightarrow$ Reason $\rightarrow$ Plan $\rightarrow$ Act $\rightarrow$ Reflect**.

```
  [START]
     │
     ▼
  [spec_extractor]       Node 1: Parses natural-language prompt into structured TaskSpec
     │
     ▼
  [feasibility_checker]  Node 2: Pre-flight checks (boundary containment, hole clearance, fillet limits)
     │
     ├──(infeasible)────────────────────────┐
     │                                      ▼
     ▼ (feasible)                      [reflector] (Node 5: Error diagnosis & parameter self-correction)
  [planner]              Node 3: CAD plan   ▲      │
     │                   (ordered tools)    │      ├──(retries left <= 3)──┐
     ▼                                      │      │                       │
  [tool_executor]        Node 4: Dispatches ┘      ▼ (retries exhausted)   │
     │                   calls via client         [END (failed)]           │
     ├──(bridge error: -32002)─────────────────────────────────────────────┘
     │
     ▼ (success & export)
  [END (completed)]
```

### Core Nodes:
1. **`spec_extractor` (`agent/nodes/spec_extractor.py`)**: Normalizes raw user prompts into a standardized `TaskSpec` (part type, outer dimensions, hole positions/diameters, fillet radii, export format/path).
2. **`feasibility_checker` (`agent/nodes/feasibility_checker.py`)**: Performs physical sanity checks before calling Fusion (e.g., verifying holes are entirely inside the plate, checking for hole-to-hole collisions, and ensuring fillet radius $\le$ wall thickness).
3. **`planner` (`agent/nodes/planner.py`)**: Synthesizes the validated spec into an ordered sequence of JSON-RPC tool calls matching [`docs/JSON_RPC_CONTRACT.md`](docs/JSON_RPC_CONTRACT.md).
4. **`tool_executor` (`agent/nodes/executor.py`)**: Sequentially executes calls against the bridge via `CADPilotClient`, capturing intermediate bounding boxes, body IDs, and profile tokens into state observations.
5. **`reflection` (`agent/nodes/reflection.py`)**: Diagnoses errors returned by the bridge (`-32002`), reads `error.data.hint`, decrements the retry budget ($\le 3$ retries), adjusts invalid parameters, and triggers replanning.

### Dual Engine Support:
* **Native LangGraph**: Compiles `langgraph.graph.StateGraph` if `langgraph` is installed in the Python environment.
* **Zero-Dependency Fallback**: Transparently runs `StandaloneCADStateMachine` using Python standard library if LangGraph is not installed. Both execute the exact same node transitions.

---

## 📁 Repository Structure

```
.
├── README.md                      # This file
├── docs/
│   ├── JSON_RPC_CONTRACT.md       # Complete JSON-RPC 2.0 API specification
│   ├── ARCHITECTURE.md            # Threading model, unit system & error design
│   └── REPORT_AGENT_CORE.md       # Technical report, state machine, evaluation & viva defense
├── agent/                         # LangGraph Agent Core (Abhijit Saha)
│   ├── state.py                  # Agent State Schema (CADState, TaskSpec, CADPlan)
│   ├── prompts.py                # System prompts and extraction templates
│   ├── graph.py                  # LangGraph StateGraph & Standalone state machine
│   ├── agent.py                  # High-level CADPilotAgent class & CLI runner
│   ├── baseline.py               # One-Shot LLM Baseline & Comparative Benchmark Runner
│   └── nodes/
│       ├── spec_extractor.py     # Node 1: Natural Language Spec Extractor
│       ├── feasibility_checker.py# Node 2: Feasibility Pre-Flight Checker
│       ├── planner.py            # Node 3: CAD Sequence Planner
│       ├── executor.py           # Node 4: Tool Execution Node
│       └── reflection.py         # Node 5: Closed-Loop Self-Correction
├── addin/                         # The Fusion 360 Add-In
│   ├── CADPilotBridge.manifest   # Fusion Add-In manifest file
│   ├── CADPilotBridge.py         # Entrypoint (run, stop, CustomEventHandler)
│   └── core/
│       ├── units.py              # Centralized unit conversion (cm <-> mm)
│       ├── errors.py             # Structured error definitions and hints
│       ├── server.py             # stdlib HTTP JSON-RPC 2.0 server
│       ├── dispatcher.py         # Main-thread tool registry & execution
│       └── tools/
│           ├── system.py         # ping, reset_design
│           ├── sketch.py         # create_sketch
│           ├── features.py       # extrude_profile, cut_hole, apply_fillet
│           ├── export.py         # export_cad (STEP, STL, F3D)
│           └── inspect.py        # inspect_brep (for Bibhukesh's checks)
├── mock/
│   ├── mock_bridge.py            # Standalone mock server (implements full contract)
│   └── canned_responses.py       # Realistic CAD bounding boxes, profiles, bodies
├── benchmarks/                    # 30-Prompt Benchmark Suite (Bibhukesh Medhi)
│   ├── __init__.py
│   ├── loader.py                  # Prompt loader, schema validator & filter helpers
│   ├── prompts_1_15.json          # Prompts 1-15 (mounting plates & L-brackets part 1)
│   └── prompts_16_30.json         # Prompts 16-30 (L-brackets part 2, standoffs, stress cases)
├── validation/                    # Validation Engine & Evaluation Harness (Bibhukesh Medhi)
│   ├── __init__.py
│   ├── rules.py                   # Volume, hole count/geometry, bbox, clearance rules
│   ├── benchmark_runner.py        # End-to-end agent + validation runner
│   └── evaluation.py              # Error taxonomy, one-shot baseline & comparative eval CLI
├── ui/                            # Streamlit Benchmark Console (Bibhukesh Medhi)
│   ├── __init__.py
│   ├── app.py                     # Interactive Streamlit dashboard (`streamlit run ui/app.py`)
│   └── wireframe.py               # SVG wireframe preview & table formatting helpers
├── client/
│   └── test_client.py            # Standalone client & CLI for end-to-end testing
├── tests/
│   ├── test_agent.py              # Agent Core unit & mock tests
│   ├── test_benchmarks.py         # 30-prompt schema & parser tests
│   ├── test_error_injection.py    # Error injection, taxonomy & baseline comparison tests
│   ├── test_fillet_export_integration.py # Native/stubbed fillet & export integration tests
│   ├── test_mock_bridge.py        # Bridge JSON-RPC contract tests
│   ├── test_nema17_integration.py # Full NEMA 17 mock agent integration tests
│   ├── test_ui_helpers.py         # Streamlit UI wireframe & helper tests
│   └── test_validation.py         # Validation rule engine tests
├── requirements.txt               # UI dependencies (`streamlit>=1.32.0`)
└── scripts/
    └── install_addin.py          # Helper to link/install Add-In into Fusion 360
```

---

## 🚀 Quickstart

### 1. Run the Mock Bridge (For Agent / Evaluator development)
No Fusion 360 required! Teammates can start immediately:
```bash
python3 mock/mock_bridge.py --port 9090
```

### 2. Test with the Standalone Client
In another terminal, test the endpoints and run the **NEMA 17 plate** sequence:
```bash
# Ping the bridge
python3 client/test_client.py ping

# Reset the design workspace
python3 client/test_client.py reset

# Run the complete NEMA 17 plate integration scenario
python3 client/test_client.py nema17

# Run the 90-degree L-bracket integration scenario
python3 client/test_client.py lbracket

# Inspect bridge tool latency & error metrics
python3 client/test_client.py metrics

# Run all test assertions (65 tests across Bridge, Agent, Benchmarks, Validation, UI & Integration)
python3 -m unittest discover -s tests -v
```

### 3. Run the Streamlit UI & Comparative Evaluation (Bibhukesh Medhi)
```bash
# Launch the Streamlit Benchmark & Validation Console
pip install -r requirements.txt
streamlit run ui/app.py

# Run the comparative evaluation harness (CADPilot Closed-Loop vs One-Shot Baseline)
python3 -m validation.evaluation --url mock
```

### 3. Run the Autonomous Agent (Abhijit Saha)
Execute the closed-loop LangGraph agent loop against Mock Bridge or live Fusion 360:
```bash
# Run agent with default NEMA 17 prompt on Mock Bridge
python3 -m agent.agent --url mock

# Run agent with custom prompt
python3 -m agent.agent "Create a 42.3mm NEMA 17 mount plate with 4mm thickness, 22mm center hole, and 4x M3 holes spaced 31mm apart with 2mm fillets, export to /tmp/nema17_plate.step" --url mock
```

### 4. Install the Real Add-In into Fusion 360
When ready to run in Fusion 360:
```bash
# Auto-detects macOS or Windows Fusion AddIns directory and creates a symlink:
python3 scripts/install_addin.py
```
Then in Fusion 360:
1. Open **Utilities > Add-Ins > Scripts and Add-Ins** (`Shift + S`).
2. Select the **Add-Ins** tab.
3. Locate **CADPilotBridge** and click **Run**.
4. Check the **Text Palette** (`Cmd + Alt + C` / `Ctrl + Alt + C`) to see the server startup log:
   `[CADPilotBridge] JSON-RPC server listening on http://127.0.0.1:9090`

