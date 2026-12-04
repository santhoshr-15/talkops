<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:0F172A,50:1E3A8A,100:0284C7&height=210&section=header&text=TalkOps&fontSize=56&fontColor=FFFFFF&animation=fadeIn&fontAlignY=38&desc=100%25%20Local-First%20Real-Time%20Voice%20IT%20Operations%20%26%20Zero-Form%20Helpdesk%20Agent&descSize=16&descAlignY=60" alt="TalkOps Hero Banner" width="100%" />

<br />

<!-- Row 1: Status & Engineering -->
<a href="https://github.com/santhoshr-15/talkops/actions/workflows/ci.yml">
  <img src="https://img.shields.io/badge/CI%20Status-Passing-10B981?style=for-the-badge&logo=githubactions&logoColor=white" alt="CI Status" />
</a>
<img src="https://img.shields.io/badge/Unit%20Tests-33%2F33%20Passed-059669?style=for-the-badge&logo=pytest&logoColor=white" alt="33/33 Unit Tests" />
<img src="https://img.shields.io/badge/Eval%20Suite-16%2F16%20Passed-0284C7?style=for-the-badge&logo=checkmarx&logoColor=white" alt="16/16 Eval Cases" />
<img src="https://img.shields.io/badge/p50%20Latency-14.31ms-7C3AED?style=for-the-badge&logo=lightning&logoColor=white" alt="14.31ms p50 Latency" />
<img src="https://img.shields.io/badge/100%25%20Local--First-%240%20Cloud-0F172A?style=for-the-badge&logo=homeassistant&logoColor=white" alt="100% Local-First / $0 Cloud" />

<br />

<!-- Row 2: Core Stack -->
<img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.11+" />
<img src="https://img.shields.io/badge/Pipecat-1.13.0-0EA5E9?style=for-the-badge" alt="Pipecat 1.13.0" />
<img src="https://img.shields.io/badge/WebRTC%20%2B%20Silero%20VAD-Full--Duplex-2563EB?style=for-the-badge&logo=webrtc&logoColor=white" alt="WebRTC + Silero VAD" />
<img src="https://img.shields.io/badge/faster--whisper-base.en%20INT8-4F46E5?style=for-the-badge" alt="faster-whisper" />
<img src="https://img.shields.io/badge/Ollama-qwen2.5%3A3b-111827?style=for-the-badge&logo=ollama&logoColor=white" alt="Ollama qwen2.5:3b" />
<img src="https://img.shields.io/badge/Kokoro--ONNX-af__heart-DB2777?style=for-the-badge" alt="Kokoro-ONNX" />
<img src="https://img.shields.io/badge/SQLite%20FTS5%20%2B%20TF--IDF-Hybrid%20RAG-0D9488?style=for-the-badge&logo=sqlite&logoColor=white" alt="SQLite FTS5 + TF-IDF" />
<img src="https://img.shields.io/badge/MCP-2.3.0%20Server-D97706?style=for-the-badge" alt="MCP Server" />

<br /><br />

<p>
  <a href="#-system-architecture">Architecture</a> •
  <a href="#-universal-3-tier-resolution-engine">3-Tier Resolution</a> •
  <a href="#-verified-benchmarks">Benchmarks</a> •
  <a href="#-quickstart">Quickstart</a> •
  <a href="#-live-console--mcp-server">Live Console &amp; MCP</a>
</p>

</div>

---

## 📊 Performance & Architecture KPI Scorecard

| Pillar | Core Engine | Key Capabilities | Verified Metric |
| :--- | :--- | :--- | :--- |
| **🎙️ Voice Pipeline** | Pipecat `1.13.0` + WebRTC + Silero VAD | Full-duplex audio streaming, `VAD_STOP_SECS=0.8`, instant barge-in interruption, `faster-whisper` (`base.en`, `int8` CPU) & `Kokoro-ONNX` TTS | **100% Local CPU** (`$0` API cost) |
| **📚 Hybrid RAG Engine** | SQLite `FTS5` (BM25) + `TF-IDF` Cosine Re-Ranker | Pre-retrieval STT acronym normalizer (`Okta`, `WireGuard`, `WSL2`, `SSH`, `MFA`), markdown-stripped prompt injection, SSE Runbook Cards | **14.31 ms p50** (`4/4` SOP Citation Grounding) |
| **🎫 Zero-Form Ticketing** | `_classify_incident()` + `BookingDB` (`ENG-1`–`ENG-8`) | Deterministic `P1–P4` priority & queue routing, multi-turn slot stitching, idempotent `IT-` tickets, one-click JSON export | **16/16 (100%)** End-to-End Task Completion |
| **🛡️ Security & Audit** | `PolicyFirewall` + SIEM JSON Logger | Pre-LLM vishing/SQLi/privilege-escalation blocker (`sudo`, `grant admin`, `bypass MFA`, `reset password`), `audit_logs` + `/readyz` | **4/4 (100%)** Vishing & Injection Block Rate |

---

## 🏗 System Architecture

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'primaryColor': '#EFF6FF', 'primaryTextColor': '#0F172A', 'primaryBorderColor': '#2563EB', 'lineColor': '#0284C7', 'secondaryColor': '#ECFDF5', 'tertiaryColor': '#FEF3C7'}}}%%
flowchart LR
    classDef audio fill:#DBEAFE,stroke:#2563EB,stroke-width:1.5px,color:#0F172A
    classDef ai fill:#E0E7FF,stroke:#4F46E5,stroke-width:1.5px,color:#0F172A
    classDef rag fill:#D1FAE5,stroke:#059669,stroke-width:1.5px,color:#0F172A
    classDef sec fill:#FEF3C7,stroke:#D97706,stroke-width:1.5px,color:#0F172A
    classDef ui fill:#FCE7F3,stroke:#DB2777,stroke-width:1.5px,color:#0F172A

    MIC["🎙️ Browser Mic / WebRTC<br/>Full-Duplex + Barge-In"]:::audio
    VAD["Silero VAD<br/>stop_secs=0.8"]:::audio
    STT["faster-whisper<br/>base.en · INT8 CPU"]:::ai
    NORM["IT Acronym Normalizer<br/>Okta · WireGuard · WSL2 · MFA"]:::rag
    RAG["Hybrid RAG Engine<br/>SQLite FTS5 + TF-IDF"]:::rag
    KB[("knowledge/*.md<br/>4 IT SOP Runbooks")]:::rag
    FW["Deterministic Slot Router<br/>&amp; Zero-Trust PolicyFirewall"]:::sec
    DB[("data/bookings.db<br/>ENG-1..8 · IT- Tickets · audit_logs")]:::rag
    LLM["Ollama Local LLM<br/>qwen2.5:3b (num_ctx=1536)"]:::ai
    TTS["Kokoro-ONNX TTS<br/>af_heart · 24 kHz"]:::ai
    UI["🖥️ Light-Mode Console (web/index.html)<br/>Runbook Card · Ticket JSON · SSE Feed"]:::ui
    MCP["🔌 Standalone MCPServer<br/>src/voice_agent/mcp_server.py"]:::ui

    MIC <--> VAD
    VAD --> STT --> NORM --> RAG
    KB -.->|Indexed Chunks| RAG
    RAG --> FW
    FW <-->|Idempotent Txns| DB
    FW --> LLM --> TTS --> MIC
    RAG -.->|SSE rag_citations| UI
    FW -.->|SSE firewall_decision &amp; ticket_created| UI
    MCP <-->|Shared Firewall &amp; DB| FW
```

---

## 🧠 Universal 3-Tier Resolution Engine

TalkOps replaces brittle single-prompt chatbots with a deterministic **3-Tier Resolution Engine** backed by multimodal visual delivery:

| Resolution Tier | Trigger Condition | System Behavior | Output Modalities |
| :--- | :--- | :--- | :--- |
| **Tier 1: Grounded SOP Citation** | Query matches indexed runbooks in `knowledge/*.md` (`vpn_and_network_sop.md`, `iam_and_sso_policy.md`, `hardware_and_wsl_sla.md`, `incident_escalation_runbook.md`) | `HybridKnowledgeBase` retrieves top-3 chunks via SQLite `FTS5` + `TF-IDF` cosine re-ranking; `_strip_markdown()` cleans prompt text for `qwen2.5:3b` | **Spoken:** 1–2 plain-English sentences (no raw CLI flags read aloud)<br/>**Visual UI:** **Copy-Ready Runbook Card** with extracted PowerShell/Bash blocks |
| **Tier 2: Novel / Out-of-Scope Guard** | Query has zero matching SOP chunks (`chunks == []`) or falls outside Tier-1 SOPs | Prompt instructs `qwen2.5:3b` never to guess or fabricate commands; recommends Tier-2 escalation per `incident_escalation_runbook.md` | **Spoken:** Explicit statement that the detail is not in the knowledge base + offer to schedule an engineer<br/>**Visual UI:** Audit entry showing 0 matching SOPs |
| **Tier 3: Zero-Form Incident Escalation** | Caller requests an engineer slot, hardware swap, or escalation (`book`, `slot`, `swap`, `ticket`, `schedule`) | Deterministic multi-turn slot router stitches `date`, `time_slot`, `customer_name`, `phone`, and verbal confirmation; `_classify_incident()` auto-routes to `ENG-1`–`ENG-8` (`P1–P4`) | **Spoken:** Confirms `IT-` ticket ID and engineer slot only after `PolicyFirewall.create_booking(..., confirmed=True)`<br/>**Visual UI:** **Structured Incident Ticket Card** + **Copy Ticket JSON** |

### Multimodal Workflow: CLI Runbook Card + Zero-Form Ticket JSON

When an employee asks *"My WireGuard VPN is giving Error 809"* and books an engineer slot, **TalkOps** keeps voice audio concise while rendering structured payloads in the right-hand inspector:

```json
{
  "ticket_id": "IT-8CE43F55",
  "status": "confirmed",
  "priority": "P2-High",
  "category": "Network & VPN",
  "routed_queue": "ENG-1/ENG-2",
  "assigned_engineer": "ENG-1",
  "employee": "Alex Rivera",
  "callback_phone": "5035550141",
  "scheduled_slot": "2026-12-11 14:30",
  "diagnostic_summary": "WireGuard VPN Error 809 blocking tunnel handshake (SOP: vpn_and_network_sop.md — WireGuard Corporate VPN)"
}
```

---

## 📈 Verified Benchmarks

Measured locally on Windows CPU (Python 3.12.6, zero GPU acceleration, `Ollama qwen2.5:3b`):

| Verification Suite | Command | Result |
| :--- | :--- | :--- |
| **Ruff Static Linter** | `uv run ruff check src tests scripts` | **All checks passed!** (`0` errors) |
| **Unit Test Suite** | `uv run pytest -q` | **33 passed, 1 skipped** (`tests/integration/test_barge_in.py` opt-in via `RUN_INTEGRATION=1`) |
| **16-Case Eval Suite** | `uv run python scripts/eval_suite.py` | **16/16 Passed (100.0%)** · `4/4` Grounding · `4/4` Vishing/SQLi Block · `1/1` Idempotency · **14.31 ms p50 / 33.59 ms p95** |
| **Live Endpoint Probe** | `GET /`, `/healthz`, `/readyz`, `/api/state`, `/api/events` | All **200 OK** · `sqlite: ok`, `ollama: ok`, SSE `connected` frame verified |

---

## 🚀 Quickstart

### Prerequisites
- **Python 3.12+** (per `pyproject.toml`) and **[uv](https://docs.astral.sh/uv/)**
- **[Ollama](https://ollama.com/)** running locally with `qwen2.5:3b`:
  ```powershell
  ollama pull qwen2.5:3b
  ```

### 1. Clone, Install & Seed Demo Data
```powershell
git clone https://github.com/santhoshr-15/talkops.git
cd talkops
cp .env.example .env
uv sync --extra local --dev
uv run python scripts/seed_demo_data.py
```

### 2. Launch TalkOps Web Console (WebRTC + SSE)
```powershell
uv run python -m voice_agent.bot
```
Open **http://localhost:7860** in Chrome/Edge (use headphones to avoid speaker-to-mic barge-in) and click **Start Voice Call**. Pipecat's default prebuilt UI remains available at `http://localhost:7860/client`.

### 3. Local Mic/Speaker Mode, Tests & Evaluation
```powershell
# Local PortAudio mic & speaker mode
uv run python -m voice_agent.main

# Quality gates
uv run ruff check src tests scripts
uv run pytest
uv run python scripts/eval_suite.py
```

---

## 🔌 Live Console & MCP Server

TalkOps exposes a standalone **Model Context Protocol (`mcp==2.3.0`)** server sharing the exact same `HybridKnowledgeBase` and `PolicyFirewall` instance:

```powershell
uv run python -m voice_agent.mcp_server
```

- **Exposed MCP Tools:** `search_knowledge`, `check_availability`, `create_booking`, `modify_booking`, `cancel_booking`
- **Production Health Probes (`bot.py`):**
  - `GET /healthz` → `{"status": "ok"}`
  - `GET /readyz` → verifies live SQLite `SELECT 1` + Ollama `/v1/models` reachability (`200` ready / `503` degraded)
  - `GET /api/state` → live `ENG-1`–`ENG-8` slots, `IT-` tickets, and `audit_logs`
  - `GET /api/events` → real-time Server-Sent Events (`agent_state`, `user_transcript`, `rag_citations`, `assistant_response`, `ticket_created`, `firewall_decision`, `turn_metrics`)

<details>
<summary><b>📂 Explore Complete Repository Architecture</b></summary>

```text
talkops/
├── .github/workflows/ci.yml             # Ruff lint, pytest, and 16-case eval_suite CI workflow
├── data/
│   └── .gitkeep                         # Runtime SQLite DB (bookings.db) is gitignored
├── knowledge/
│   ├── vpn_and_network_sop.md           # WireGuard Error 809, DNS flush, Wi-Fi 802.1X cert renewal
│   ├── iam_and_sso_policy.md            # Okta MFA sync, SSH Ed25519 rotation, Zero-Trust rules
│   ├── hardware_and_wsl_sla.md          # Battery/keyboard SLAs, loaner pool, .wslconfig memory cap
│   └── incident_escalation_runbook.md   # P1–P4 SLAs, 15-min engineer hold, Tier-2 escalation
├── scripts/
│   ├── eval_suite.py                    # 16-case automated grounding, security & latency benchmark
│   ├── seed_demo_data.py                # Resets SQLite DB & seeds ENG-1..8 + sample IT tickets
│   ├── audio_devices.py                 # PortAudio device inspector
│   ├── vad_check.py                     # Live Silero VAD confidence meter
│   ├── webrtc_call.py                   # Simulated WebRTC WAV caller
│   └── phone_call.py                    # Simulated 8 kHz Twilio media-stream caller
├── src/voice_agent/
│   ├── bot.py                           # FastAPI runner, WebRTC, SSE /api/events, /healthz, /readyz
│   ├── main.py                          # Local PortAudio mic/speaker entrypoint
│   ├── config.py                        # Environment-driven config & TalkOps system prompt
│   ├── pipeline.py                      # Pipecat VAD -> STT -> RAG/Firewall -> LLM -> TTS pipeline
│   ├── services.py                      # faster-whisper, Ollama (qwen2.5:3b), Kokoro-ONNX factories
│   ├── rag.py                           # FTS5 + TF-IDF HybridKnowledgeBase, _classify_incident, router
│   ├── booking_db.py                    # SQLite store (tables ENG-1..8, reservations, audit_logs)
│   ├── tools.py                         # Zero-Trust PolicyFirewall & SIEM-ready JSON logger
│   ├── mcp_server.py                    # Standalone MCPServer exposing 5 TalkOps tools
│   ├── events.py                        # Thread-safe async pub/sub bus for SSE telemetry
│   └── metrics/
│       ├── observer.py                  # Per-turn stage latency observer -> JSONL + SSE
│       └── summarize.py                 # p50 / p95 / max latency summarizer
├── tests/
│   ├── test_rag.py                      # Acronym normalization, hybrid RAG, _classify_incident tests
│   ├── test_booking_firewall.py         # PolicyFirewall, idempotency, queue routing & SIEM audit tests
│   ├── test_mcp_server.py               # MCP tool registration & firewall enforcement tests
│   ├── test_turn_observer.py            # Latency observer frame-sequence tests
│   └── integration/test_barge_in.py     # Opt-in end-to-end barge-in integration test
├── web/index.html                       # Self-contained light-mode WebRTC + SSE telemetry console
├── Dockerfile                           # python:3.11-slim + uv (Python 3.12) with /healthz check
├── .env.example                         # Local & cloud environment template
├── LICENSE                              # MIT License (Copyright (c) 2026 Santhosh Kumar R)
└── pyproject.toml                       # Package metadata (talkops), dependencies, Ruff & Pytest
```

</details>

<div align="center">
  <img src="https://capsule-render.vercel.app/api?type=waving&color=0:0F172A,50:1E3A8A,100:0284C7&height=110&section=footer" alt="TalkOps Footer" width="100%" />
</div>
