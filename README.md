# CADPilot

CADPilot turns natural-language requests for cubes, rectangular blocks, mounting plates, L-brackets, and
standoffs into CAD features. n8n controls the generation workflow. Python
uses the Google Gemini API to extract a structured specification, validates
it locally, plans CAD operations, and talks to the Fusion add-in or mock bridge.

## Start CADPilot

### 1. Import and publish the n8n workflow

Open n8n at [localhost:5678](http://localhost:5678). Choose the workflow file
for how n8n is running:

| n8n runtime | Import this file | Python service address inside the workflow |
| --- | --- | --- |
| Docker Desktop on macOS | [cadpilot-n8n-docker.json](workflows/cadpilot-n8n-docker.json) | `http://host.docker.internal:8765` |
| Directly on the host | [cadpilot-n8n.json](workflows/cadpilot-n8n.json) | `http://127.0.0.1:8765` |

In a new workflow, open the canvas **⋯** menu, choose **Import from File**,
then save and publish. Unpublish any older CADPilot workflow using the same
`cadpilot-generate` webhook path before publishing the replacement.

### 2. Start the Python CAD service

Create a [Gemini API key](https://aistudio.google.com/apikey) in a Google
AI Studio free-tier project. Free-tier usage is subject to project limits. From the repository, enter the key at the hidden
prompt in macOS Terminal (zsh), then start the service:

```zsh
read -rs 'GEMINI_API_KEY?Gemini API key: '
export GEMINI_API_KEY
echo
python3 -m agent.n8n_service --bridge mock
```

The default is Gemini extraction using `gemini-3.1-flash-lite`. Set
`GEMINI_MODEL` in the service environment to override the model. The key
stays in the Python process environment. The workflow export and Streamlit
settings contain no credentials. The existing n8n workflow calls the same
extraction endpoint and needs no reimport.

To reproduce the offline workflow without API calls, start the service with
the rules extractor explicitly:

```bash
python3 -m agent.n8n_service --bridge mock --extractor rules
```

The Python service listens on port **8765**. Mock mode simulates geometry and
writes placeholder STEP files. Bridge mode controls CAD execution independently of model extraction. For native output, follow the Fusion setup
below and start this service with `--bridge fusion`.

### 3. Submit a prompt

**Dashboard.** Create the virtual environment once, then call its Python
interpreter directly. If the repository was moved and the interpreter itself
fails, create a fresh environment in the current checkout.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run ui/app.py --server.address 127.0.0.1
```

Open [localhost:8501](http://localhost:8501), enter a prompt, and click **Generate model**. The dashboard
shows the extraction provider/model, bridge mode, validation, and export path.

**Terminal.** The client calls the same published webhook:

```bash
python3 -m agent.n8n_client \
  'Create a 42.3mm NEMA 17 mount plate with 4mm thickness, a 22mm center hole, four M3 holes spaced 31mm apart, and 1mm fillets.'
```

Both entry points call `http://127.0.0.1:5678/webhook/cadpilot-generate` by
default. View published runs under **Executions** in n8n to inspect individual
node inputs and outputs. To watch the nodes in the editor, click **Execute
workflow** to start the test listener, then use the **Test URL** in the
dashboard or pass it as `--webhook` to the client. Start the listener again
before another test request.

### Use Autodesk Fusion for a real STEP export

1. Save your work and quit Fusion. From the repository run
   `python3 scripts/install_addin.py` to link the add-in to the current
   checkout. Rerun the installer if the repository moves.
2. Reopen Fusion. Choose **Utilities → Add-Ins → Scripts and Add-Ins**,
   select **CADPilotBridge** on the **Add-Ins** tab, and click **Run**.
3. Look for the bridge listening on `http://127.0.0.1:9090` in the Text
   Commands palette. Activate a disposable blank design. CADPilot resets
   the active design during generation.
4. Stop the existing Python service first, then run
   `python3 -m agent.n8n_service --bridge fusion`. Submit a prompt from
   the dashboard or CLI. Confirm `bridge_mode: fusion` and
   `status: completed` in the output. The default export directory is
   `/tmp/cadpilot-n8n-exports/`.

### Troubleshooting

| Symptom | What to check |
| --- | --- |
| Port 8765 already in use | Stop the existing CADPilot service before starting another one or switching bridge modes. On macOS, identify the listener with `lsof -nP -iTCP:8765 -sTCP:LISTEN`. |
| Test webhook returns 404 | Start **Execute workflow** in the editor and send the request to the displayed Test URL. For the production URL, publish the workflow first. |
| Gemini API error | Check the API key, project eligibility, rate limits, or model access. The service reports the provider error and stops extraction. |
| HTTP 502 | Check that the Python service is running and that you imported the workflow for your n8n runtime. In Docker, the HTTP Request nodes use `host.docker.internal`. |
| Fusion bridge unavailable | Start CADPilotBridge in Fusion and check port 9090. The n8n service checks that the bridge reports the configured mode. |
| `python` unavailable after activation | Use `.venv/bin/python` directly. Activation scripts can retain the old path after a repository move. |

## Basic solids

Try `Create a 4 × 4 × 4 mm cube` or `Create a rectangular block 2 m wide,
3 m long, and 1 m tall`. Each side of a rectangular solid may be up to
10 m (10,000 mm). CADPilot uses a rectangular sketch and extrudes it by
the requested thickness.

## Architecture

```mermaid
flowchart LR
    A["Streamlit or Python CLI"] --> W["n8n webhook"]
    W --> L["Gemini extracts structured CAD parameters"]
    L --> P["Feasibility → plan"]
    P --> E["Execute → validate"]
    E -->|Recoverable error| R["Reflect and retry"]
    R --> P
    E -->|Valid geometry| X["Export STEP"]
    X --> O["Return webhook result"]
    P -. "Python CAD stages" .-> S["Local CADPilot service"]
    E -. "Python CAD stages" .-> S
    X -. "Python CAD stages" .-> S
    S --> B["Fusion JSON-RPC or mock simulator"]
```

The model returns geometry parameters. Python validates the supported recipe
and owns paths and tool calls. Unsupported or incomplete requests stop before
CAD execution. The workflow branches on each stage result and bounds retries through the
Python reflection state. The backend holds one active n8n job at a time to
avoid interleaved modeling operations. Fusion API calls run on its main
thread through `CustomEvent`.

- [Architecture and bridge internals](docs/ARCHITECTURE.md)
- [JSON-RPC contract](docs/JSON_RPC_CONTRACT.md)
- [Agent core, evaluation, and viva notes](docs/REPORT_AGENT_CORE.md)

## Offline evaluation

The evaluation harness uses the rule extractor and in-process simulator to
reproduce the existing benchmark results. These numbers measure the offline
configuration. Use the n8n dashboard or webhook client for interactive generation.

```bash
python3 -m unittest discover -s tests -v
python3 -m validation.evaluation --url mock
```

The mock comparison covers 30 prompts. The agent matched **30/30** expected
outcomes, including one correct rejection. The open-loop baseline matched
**29/30**. The separate native n8n smoke test generated a NEMA 17 plate in
Fusion. The 30-prompt evaluation used the mock bridge.

## Team contributions

- **Jaidev Basandrai** — Fusion add-in, JSON-RPC bridge, main-thread dispatch,
  mock tools, and CAD export.
- **Abhijit Saha** — agent graph, prompt extraction, feasibility, planning,
  execution, and recovery.
- **Bibhukesh Medhi** — B-Rep validation, benchmark dataset, comparative
  evaluation, and Streamlit dashboard.
