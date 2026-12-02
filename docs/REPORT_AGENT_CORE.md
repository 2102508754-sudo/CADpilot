# CADPilot Agent Core: Technical Report & Viva Defense
**Parametric Autonomous Mechanical CAD Synthesis & Closed-Loop Reflection Engine**

* **Author:** Abhijit Saha (Agent Core Lead)
* **Project:** CADPilot (AI-Powered Autonomous Mechanical CAD Copilot for Autodesk Fusion 360)
* **Date:** November 2026
* **Status:** Mock evaluation and native Fusion NEMA 17 smoke test complete.

---

## 1. Executive Summary

Traditional AI approaches to Computer-Aided Design (CAD) rely heavily on **One-Shot Script Generation**, wherein a Large Language Model (LLM) is prompted to write an entire monolithic Python script calling CAD APIs (e.g. `adsk.fusion.*` or `FreeCAD`). One-shot code generation can fail for several reasons:
1. **Geometric Hallucination**: Generating holes outside plate boundaries or specifying fillet radii exceeding solid wall thicknesses.
2. **API & Unit Fragility**: Hallucinating non-existent method signatures or mixing millimeters and centimeters.
3. **Open-Loop Execution**: A single runtime error causes the entire script to abort, leaving no structured diagnostic feedback or recovery path.

To overcome these fundamental limitations, **CADPilot Agent Core** introduces a closed-loop agentic architecture:
$$\text{Perceive} \longrightarrow \text{Reason} \longrightarrow \text{Plan} \longrightarrow \text{Act} \longrightarrow \text{Reflect}$$

The current application uses **n8n** to coordinate Python CAD stages.
In deployed generation, Gemini extracts a schema-constrained specification.
Python checks recipe compatibility and feasibility before planning geometry.
The previous benchmark results use rule extraction and the mock bridge. n8n routes feasible builds through planning, bridge execution, B-Rep validation, and STEP export. Recoverable errors loop back to planning via reflection. The offline benchmark harness uses an in-process runner to exercise the same CAD stages. Crucially, the Agent Core incorporates:
* **Pre-Flight Geometric Feasibility Engine**: Catches physical contradictions analytically *before* invoking expensive CAD kernel operations.
* **Deterministic Sequence Planner**: Synthesizes structured JSON-RPC tool calls adhering to a strict schema.
* **Closed-Loop Reflection & Self-Correction**: Ingests actionable error hints from the CAD kernel and autonomously adjusts parameters without human intervention.

---

## 2. Agent State and Routing

### 2.1 State Representation (`CADState`)

The entire agent state is modeled as a strongly-typed dictionary (`CADState`):

```python
class CADState(TypedDict):
    user_prompt: str                     # Original natural language design prompt
    spec: Optional[Dict[str, Any]]       # Normalized TaskSpec (dimensions, holes, fillets, export)
    plan: Optional[Dict[str, Any]]       # Synthesized CADPlan (ordered list of tool steps)
    current_step_index: int              # Execution pointer in CADPlan
    observations: List[Dict[str, Any]]   # Per-step observations (sketch IDs, tokens, bounding boxes)
    error: Optional[str]                 # Current active error string (if any)
    status: str                          # "idle" | "parsing" | "checking" | "planning" | 
                                         # "executing" | "reflecting" | "validating" | 
                                         # "completed" | "failed"
    reflection: Dict[str, Any]           # Diagnostic state (retry_count, hints, last_error_tool)
    model_history: List[Dict[str, Any]]  # Timeline of created bodies, profiles, and export artifacts
```

### 2.2 State Transition Topology

The diagram describes the Python stage model. In deployed generation, n8n executes these stages through separate HTTP nodes and records their outputs in the execution history.

The state machine topology is strictly directed and acyclic under nominal conditions, with a bounded cyclic loop for self-correction:

```
                      +-------------------+
                      |      [START]      |
                      +---------+---------+
                                |
                                v
                   +-------------------------+
                   |   spec_extractor_node   |
                   +------------+------------+
                                |
                   (Valid Spec) | (Parse Error)
                                +------------------------+
                                |                        |
                                v                        v
                 +-----------------------------+   +-----------+
                 |  feasibility_checker_node   |   |  [FAILED] |
                 +--------------+--------------+   +-----------+
                                |                        ^
                  (Feasible)    | (Infeasible)           | (Retries > 3)
         +----------------------+--------------------+   |
         |                                           |   |
         v                                           v   |
+-----------------+   (Execution Failure)    +-------------------+
|  planner_node   | <----------------------- |  reflection_node  |
+--------+--------+                          +---------+---------+
         |                                             ^
         v                                             |
+-------------------+                                  |
| tool_executor_node| ---------------------------------+
+--------+----------+      (Bridge / Kernel Error -32002)
         |
         | (All steps executed & B-Rep validated)
         v
+-------------------+
|    export_node    |
+--------+----------+
         |
         v
  +---------------+
  |  [COMPLETED]  |
  +---------------+
```

### 2.3 Decision Logic & Routing Functions

1. **`route_after_spec(state)`**:
   * If `status == "failed"`, transition to `END` (`failed`).
   * Otherwise, transition to `feasibility_checker`.
2. **`route_after_feasibility(state)`**:
   * If `status == "planning"`, transition to `planner`.
   * If `status == "reflecting"`, route directly to `reflection` (enabling pre-flight parameter healing).
   * Otherwise, transition to `END` (`failed`).
3. **`route_after_planner(state)`**:
   * If `status == "executing"`, transition to `tool_executor`.
   * Otherwise, transition to `END` (`failed`).
4. **`route_after_executor(state)`**:
   * If `status in ("completed", "validating")`, transition to `export_node` $\rightarrow$ `END`.
   * If `status == "reflecting"`, transition to `reflection_node`.
   * Otherwise, transition to `END` (`failed`).
5. **`route_after_reflection(state)`**:
   * Checks `state["reflection"]["retry_count"] <= 3`.
   * If budget remains and a remediation strategy is generated, transition back to `planner` (or `feasibility_checker`).
   * If retries exceed 3 or error is unrecoverable, transition to `END` (`failed`).

---

## 3. Pre-Flight Geometric Feasibility Engine

The Feasibility Pre-Flight Checker (`agent/nodes/feasibility_checker.py`) evaluates mathematical constraints before emitting any CAD bridge requests.

### 3.1 Mathematical Formulations

#### 1. Rectangular Boundary Containment
For a plate centered at $(0,0)$ with width $W$ and height $H$, every hole $k$ at position $(x_k, y_k)$ with diameter $d_k$ ($r_k = d_k / 2$) and minimum edge margin $\delta_{\text{margin}}$ must satisfy:
$$|x_k| + r_k + \delta_{\text{margin}} \le \frac{W}{2}$$
$$|y_k| + r_k + \delta_{\text{margin}} \le \frac{H}{2}$$

#### 2. Circular Plate Containment
For a circular disk with outer diameter $D_{\text{outer}}$ ($R_{\text{outer}} = D_{\text{outer}} / 2$):
$$\sqrt{x_k^2 + y_k^2} + r_k + \delta_{\text{margin}} \le R_{\text{outer}}$$

#### 3. Inter-Feature Hole Collision Detection
For any pair of holes $i$ and $j$ at positions $p_i = (x_i, y_i)$ and $p_j = (x_j, y_j)$ with radii $r_i$ and $r_j$:
$$\|p_i - p_j\|_2 = \sqrt{(x_i - x_j)^2 + (y_i - y_j)^2} \ge r_i + r_j + \delta_{\text{wall\_min}}$$
Where $\delta_{\text{wall\_min}}$ is the minimum structural wall thickness (default $1.5\text{ mm}$). If this inequality is violated, the holes physically merge or compromise structural integrity.

#### 4. Fillet Parameter Limits
Fillet operations on solid edges must not self-intersect or consume the solid geometry:
$$r_{\text{fillet}} \le \text{thickness}$$
$$r_{\text{fillet}} \le \min\left(\frac{W}{2}, \frac{H}{2}\right)$$

#### 5. Part Family Specific Constraints
* **L-Brackets**: Vertical leg length $L_1 > t_{\text{wall}}$ and horizontal leg length $L_2 > t_{\text{wall}}$, with flange width $W > 0$.
* **Cylindrical Standoffs**: Concentric bore diameter $d_{\text{bore}} < D_{\text{outer}} - 2 \cdot t_{\text{wall\_min}}$.

---

## 4. CAD Sequence Planning & Part Family Recipes

The CAD Sequence Planner (`agent/nodes/planner.py`) deterministically synthesizes parametric commands complying with the JSON-RPC 2.0 contract.

### 4.1 Part Family Recipes

#### Recipe 1: Mounting Plates (NEMA 17, NEMA 23, Custom Flanges)
1. `reset_design()`: Clear active document workspace.
2. `create_sketch(plane="xy", shapes=[rectangle(W, H, center=(0,0))])`: Returns `sketch_id`, `profile_tokens`.
3. `extrude_profile(profile_token="profile_0", distance=thickness, operation="new_body")`: Creates solid body `body_0`.
4. `cut_hole(face="top", center=(0,0), diameter=pilot_dia, depth="through")`: Cuts central pilot bore.
5. For each bolt position $(x_i, y_i)$: `cut_hole(face="top", center=(x_i, y_i), diameter=bolt_dia, depth="through")`.
6. `apply_fillet(edges="all_vertical_edges", radius=fillet_radius)`: Rounds exterior corners.
7. `export_cad(format="step", output_path=...)`: Serializes final solid to STEP/STL/F3D.
8. `inspect_brep(body_id="body_0")`: Validates bounding box, face count, and volume.

#### Recipe 2: 90-Degree L-Brackets with Flange Holes
1. `reset_design()`.
2. `create_sketch(plane="xy", shapes=[rectangle(leg2, width, center=(leg2/2, width/2))])`: Base horizontal flange.
3. `extrude_profile(profile_token="profile_0", distance=thickness, operation="new_body")`.
4. `create_sketch(plane="yz", shapes=[rectangle(width, leg1, center=(width/2, leg1/2))])`: Upright vertical flange.
5. `extrude_profile(profile_token="profile_1", distance=thickness, operation="join")`: Merges flanges seamlessly.
6. `cut_hole(face="horizontal", center=..., diameter=..., depth="through")`: Base mounting holes.
7. `cut_hole(face="vertical", center=..., diameter=..., depth="through")`: Upright mounting holes.
8. `apply_fillet(edges="all_edges", radius=fillet_radius)`.
9. `export_cad(format="step", output_path=...)`.

#### Recipe 3: Cylindrical Standoffs / Spacers
1. `reset_design()`.
2. `create_sketch(plane="xy", shapes=[circle(diameter=OD, center=(0,0))])`.
3. `extrude_profile(profile_token="profile_0", distance=height, operation="new_body")`.
4. `cut_hole(face="top", center=(0,0), diameter=bore_dia, depth=depth)`: Concentric bore (through or blind).
5. `export_cad(format="step", output_path=...)`.
6. `inspect_brep(body_id="body_0")`.

### 4.2 Multi-Hole Pattern Planners
* **Linear Array Planner**: Computes coordinate pitch vectors $\vec{p}_k = \vec{p}_0 + k \cdot \Delta \vec{s}$ along $X$ or $Y$.
* **Pitch-Circle Diameter (PCD) Planner**: Distributes $N$ holes at radius $R = \text{PCD} / 2$ with angular spacing $\theta_k = \theta_0 + k \frac{2\pi}{N}$:
$$(x_k, y_k) = \left(R \cos\theta_k, \; R \sin\theta_k\right)$$

---

## 5. Closed-Loop Reflection & Autonomous Self-Correction

The hallmark of CADPilot is its ability to recover from modeling failures autonomously without human debugging.

### 5.1 Structured Hint Ingestion

When the CAD kernel rejects an operation (e.g., ASM kernel error during filleting), the bridge raises a structured JSON-RPC error:
```json
{
  "code": -32002,
  "message": "GeometryError: Fillet radius 50.0mm exceeds maximum allowable radius for wall thickness 4.0mm.",
  "data": {
    "tool": "apply_fillet",
    "hint": "Reduce fillet radius to <= 2.0mm to avoid consuming adjacent planar faces.",
    "params": {"radius": 50.0, "edges": "all_vertical_edges"}
  }
}
```

The Reflection Node (`agent/nodes/reflection.py`):
1. **Parses the Hint**: Extracts numeric boundaries from `data.hint` using regular expressions.
2. **Evaluates Parameter Feasibility**: If the hint suggests `radius <= 2.0mm`, it automatically clamps `spec.fillets.radius = 2.0`.
3. **Decrements Step Radius**: If no explicit numeric hint is present, it applies a conservative heuristic decrement ($\Delta r = 0.5 \cdot r_{\text{current}}$).
4. **Maintains Retry Budget**: Increments `retry_count`. If `retry_count <= 3`, state routes to `planning`; if $> 3$, it safely terminates to prevent infinite loops.
5. **Re-Plan & Re-Execute**: The planner generates a revised plan with the healed parameter and executes it from scratch via `reset_design()`.

### 5.2 Verification: The 50mm Fillet Injection Test

To formally verify this behavior, `test_21_autonomous_closed_loop_self_correction_2nd_attempt` injects an impossible prompt:
> *"Create a 42.3mm NEMA 17 plate with 4mm thickness, 22mm center hole, and 50mm corner fillets, export to /tmp/autonomous_correction.step"*

**Execution Trace:**
* **Attempt 1**: Planner assigns fillet radius $r = 50.0\text{ mm}$. Bridge throws `GeometryError` (`-32002`).
* **Reflection**: Catches error, reads hint, updates `spec.fillets.radius` to $2.0\text{ mm}$, sets `retry_count = 1`.
* **Attempt 2**: Planner synthesizes plan with $r = 2.0\text{ mm}$. Tool executor completes all 8 steps, exports STEP file, and validates B-Rep volume.
* **Result**: `status = "completed"` with 0 human interventions.

---

## 6. Open-Loop Baseline vs. Agent Core

The evaluation harness runs both workflows on the same 30 prompts, covering mounting plates, brackets, standoffs, and stress cases. It uses the same deterministic spec extractor and planner in both workflows. The open-loop baseline executes the planned tool calls once, while CADPilot adds feasibility checks, B-Rep validation, and retries. The benchmark uses the in-process mock bridge.

```bash
python3 -m validation.evaluation --url mock --output /tmp/cadpilot-evaluation.json
```

| Metric | Open-loop baseline | CADPilot agent |
|---|---:|---:|
| Prompts evaluated | 30 | 30 |
| Modeling runs completed | 28 | 29 |
| Expected outcomes matched | 29 / 30 (96.67%) | 30 / 30 (100%) |
| Total retries | 0 | 2 |

The expected-outcome metric counts a correct rejection of an infeasible prompt as a pass. A separate native smoke test through the staged Docker n8n workflow generated a NEMA 17 plate and reached validation and export in Fusion. The full benchmark suite used the mock bridge.

---

## 7. Viva Defense & Technical Questions (Abhijit Saha)

Below are the comprehensive technical defenses prepared for the final project viva.

### Q1: Why does CADPilot use explicit workflow branches?

n8n makes the preflight checks, validation, recovery, and export visible
in each execution. The Python stages use structured data so they can be
tested independently and replayed on the mock bridge.

### Q2: How does the agent prevent infinite retry loops and catastrophic parameter drifting?
> **Defense:**
> Infinite loops and drift are prevented through three strict architectural boundaries:
> 1. **Hard Retry Budget**: The `CADState` maintains a persistent `retry_count`. The routing function `route_after_reflection` enforces `retry_count <= 3`. If the budget is exhausted, the agent transitions unconditionally to `END (failed)`.
> 2. **Distinction Between Parametric Slips vs Fundamental Contradictions**: Parameter slips (e.g. fillet radius too large) are recoverable via hint parsing and clamping. Topological contradictions (e.g. requesting a 40mm hole on a 30mm plate) are categorized as unrecoverable physical impossibilities; the reflection engine explicitly avoids mutating user-specified functional constraints (e.g. it will never silently enlarge the plate to fit an impossible hole), failing cleanly with an actionable diagnostic.
> 3. **Clean Design Reset**: Every retry begins with `reset_design()`, preventing contaminated partial geometry or stale entity tokens from accumulating in the CAD database.

### Q3: How are geometric entity tokens tracked across multi-step modeling operations?
> **Defense:**
> In Autodesk Fusion, sketch profiles, bodies, and faces receive dynamic internal IDs that cannot be predicted ahead of time.
> Our Agent Core solves this via the **Observation Parser & Token Lineage Registry** (`agent/nodes/executor.py`):
> 1. When `create_sketch` executes, the bridge inspects the sketch and returns tokens for all closed profiles (e.g. `profile_0`, `profile_1`).
> 2. The observation parser registers these tokens into `state["observations"]` and updates `state["model_history"]`.
> 3. When the planner references a profile, the executor binds the symbolic reference to the concrete token returned by the bridge.
> 4. For subsequent operations, named topological face references (`top`, `bottom`, `xy`, `yz`) are resolved by the bridge's geometric analyzer, ensuring that holes and joins bind to the correct physical surfaces regardless of internal naming churn.

### Q4: How is reproducibility guaranteed without requiring a live Fusion 360 license on every test machine?
> **Defense:**
> We engineered a **dual-bridge testing harness**:
> 1. **Standalone Stateful Mock Bridge** (`mock/mock_bridge.py`): Emulates 100% of the JSON-RPC tool contracts, tracking sketch IDs, solid bodies, cylindrical hole features, bounding boxes, and volume calculations entirely in standard Python.
> 2. **In-Process Fallback**: `CADPilotClient` automatically detects if a live Fusion HTTP server is running on port 9090 / 55453; if unreachable, it falls back to the in-process mock engine seamlessly.
> 3. **100% Test Automation**: All 76 unit and integration tests execute in $< 0.6$ seconds on standard CI/CD runners without proprietary CAD dependencies.

---

## 8. Summary of Completed Deliverables (Abhijit Saha)

* [x] **LangGraph State Machine Architecture (`agent/agent.py`, `agent/state.py`)**: Dual-engine support (LangGraph StateGraph + StandaloneCADStateMachine fallback).
* [x] **Spec Extractor Node (`agent/nodes/spec_extractor.py`)**: Standardized natural-language extraction supporting mounting plates, L-brackets, standoffs, linear hole patterns, PCD bolt circles, and fillets.
* [x] **Feasibility Checker Node (`agent/nodes/feasibility_checker.py`)**: Full analytical pre-flight geometry checks for boundary containment, hole collision, fillet thickness limits, and part family validity.
* [x] **CAD Sequence Planner Node (`agent/nodes/planner.py`)**: Deterministic plan generation for Mounting Plates, L-Brackets, Standoffs, and Multi-Hole arrays.
* [x] **Tool Executor Node & Observation Parser (`agent/nodes/executor.py`)**: Structured observation parsing, token lineage tracking, B-Rep volume validation.
* [x] **Reflection & Self-Correction Node (`agent/nodes/reflection.py`)**: Actionable error diagnosis, hint extraction, automatic fillet decrementing, bounded retry budget.
* [x] **Open-Loop Baseline & Comparative Evaluation (`agent/baseline.py`)**: Open-loop baseline and benchmark runner compiling comparative success and error metrics.
* [x] **Comprehensive Test Suite (`tests/test_agent.py`, `tests/test_error_injection.py`)**: Agent core and error-injection tests passed. With loopback access, 76 of 77 tests passed and the test requiring Fusion's Python runtime was skipped.
* [x] **Viva Defense Documentation (`docs/REPORT_AGENT_CORE.md`)**: Complete architectural justification, mathematical derivations, and viva Q&A guide.
