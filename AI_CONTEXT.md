# CADPilot project context

CADPilot generates mounting plates, L-brackets, and standoffs from
natural-language dimensions. Live n8n generation uses Gemini Structured
Outputs to extract parameters, followed by a deterministic planner.
The offline benchmark and baseline use rule extraction.

## Current runtime

- **UI and CLI:** `ui/app.py` submits to n8n. `agent/n8n_client.py`
  submits natural-language prompts to the same published webhook as the UI.
- **Orchestration:** `workflows/cadpilot-n8n.json` is for host-installed n8n.
  `workflows/cadpilot-n8n-docker.json` is for Docker Desktop on macOS. Both
  accept POST requests at `/webhook/cadpilot-generate` and route extraction,
  feasibility, planning, modeling, validation, reflection, and export.
- **CAD service:** `python3 -m agent.n8n_service --bridge mock|fusion` requires
  `GEMINI_API_KEY` by default and listens
  on 127.0.0.1:8765. Docker Desktop reaches it as `host.docker.internal:8765`.
  Stage endpoints under `/jobs` reuse the existing functions in
  `agent/nodes/`. One active job owns the bridge until completion or lease
  expiry. Stage tokens rotate after a successful stage.
- **Extraction:** `agent/gemini_extractor.py` requests a strict geometry schema
  from the Gemini API and checks recipe compatibility before planning.
  `GEMINI_MODEL` overrides the Gemini 3.1 Flash-Lite default. Use
  `--extractor rules` for offline service tests. The model never controls
  the export path or calls Fusion tools.
- **Bridge:** Autodesk Fusion loads `addin/CADPilotBridge.py` and listens
  on 127.0.0.1:9090. A background HTTP handler queues work to the main UI
  thread through a `CustomEvent`. Keep the add-in dependency-free.
  Fusion uses centimeters and radians internally. JSON-RPC uses millimeters
  and degrees, with conversions centralized in `addin/core/units.py`.
- **Exports:** The n8n service assigns unique STEP paths under
  `/tmp/cadpilot-n8n-exports/`. Mock files are placeholders. Use a disposable
  Fusion design during native generation because CADPilot resets the design.
- **Offline evaluation:** The test suite and mock evaluation reuse the
  CAD stages in process for reproducible coverage.


## Verification and documentation

- The staged Docker n8n workflow completed a native Fusion NEMA 17 run,
  recorded in local n8n execution #38.
- The 30-prompt comparative evaluation uses the mock bridge and measures
  expected outcomes, including correct rejection. CADPilot matched 30/30
  and the open-loop baseline matched 29/30.
- Run `python3 -m unittest discover -s tests -v` for automated checks and
  `python3 -m validation.evaluation --url mock` for the benchmark.
- See `README.md` for setup, `docs/ARCHITECTURE.md` for the system design,
  and `docs/JSON_RPC_CONTRACT.md` for tool schemas.
