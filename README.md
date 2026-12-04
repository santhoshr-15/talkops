<div align="center">

# 🛡️ TalkOps

### Real-Time Voice IT Operations & Helpdesk Agent

[![CI Quality Gate](https://github.com/santhoshr-15/talkops/actions/workflows/ci.yml/badge.svg)](https://github.com/santhoshr-15/talkops/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-111827?style=flat-square&logo=python&logoColor=white)
![Pipecat 1.13](https://img.shields.io/badge/Pipecat-1.13.0-0F766E?style=flat-square)
![Local-First CPU](https://img.shields.io/badge/Inference-100%25_Local_CPU-2563EB?style=flat-square)
![Zero-Trust Firewall](https://img.shields.io/badge/Security-Zero--Trust_PolicyFirewall-DC2626?style=flat-square)
![MCP Ready](https://img.shields.io/badge/Protocol-MCP_2.3-7C3AED?style=flat-square)

**Sub-second local retrieval · Full-duplex WebRTC barge-in · Multimodal CLI runbook cards · SIEM-ready vishing defense**

[Architecture](#-system-architecture) · [Working Flow](#-end-to-end-working-flow) · [Real Benchmarks](#-verified-experimental-benchmarks) · [Demerit Mitigations](#-engineering-trade-offs--demerit-mitigations) · [Quickstart](#-quickstart)

</div>

---

## ⚡ Why TalkOps?

Enterprise IT helpdesks face three compounding bottlenecks: **repetitive Tier-1 ticket backlogs** (VPN, Okta MFA, WSL2, hardware swaps), **LLM hallucination on internal SOPs**, and **voice social engineering (*vishing*)**.

**TalkOps** solves all three on **100% local hardware (zero cloud APIs)**—pairing a full-duplex WebRTC voice pipeline with hybrid lexical-semantic retrieval, deterministic slot routing, a Zero-Trust `PolicyFirewall`, and a real-time Server-Sent Events (SSE) telemetry console.

| Capability | Implementation | Impact |
| :--- | :--- | :--- |
| **Full-Duplex Voice + Barge-In** | WebRTC + Silero VAD + `faster-whisper` (`base.en`) + `Kokoro-ONNX` (`af_heart`) | Natural interruption handling with zero external audio APIs |
| **Multimodal Command Delivery** | Spoken 1–2 sentence summary + live SSE **Copy-Ready Runbook Card** | Eliminates the pain of listening to raw CLI flags over audio |
| **Hybrid IT SOP Retrieval** | SQLite `FTS5` (BM25) + `TF-IDF` re-ranking + STT acronym normalizer | **100% citation grounding** across VPN, IAM, WSL2, and SLA docs |
| **Zero-Trust PolicyFirewall** | Pre-LLM deterministic slot extractor + regex/SQLi/vishing blocker + SIEM JSON logs | **100% block rate** on privilege-escalation & prompt-injection calls |
| **Transactional Slot & MCP Layer** | Idempotent SQLite scheduler (`ENG-1`–`ENG-8`) + standalone `MCPServer` | Conflict-free desk-side engineer bookings (`IT-` tickets) |

---

## 🏗 System Architecture

```mermaid
flowchart LR
    subgraph Client["Browser Console (http://localhost:7860)"]
        MIC["WebRTC Audio + Barge-In"]
        UI["Live SSE Telemetry UI\n• Transcript & SOP Pills\n• Copy-Ready CLI Card\n• ENG-1..ENG-8 Slot Grid\n• Firewall Audit Feed"]
    end

    subgraph Pipeline["Pipecat Real-Time Frame Pipeline"]
        VAD["Silero VAD"]
        STT["faster-whisper\n(base.en · INT8)"]
        NORM["IT Acronym Normalizer\n(Okta · WireGuard · WSL2 · MFA)"]
        RAG["Hybrid RAG Engine\nSQLite FTS5 + TF-IDF"]
        ROUTER["Deterministic Slot Router\n& Zero-Trust PolicyFirewall"]
        LLM["Ollama Local LLM\nqwen2.5:3b (num_ctx=1536)"]
        TTS["Kokoro-ONNX TTS\n(af_heart · 24kHz)"]
    end

    subgraph State["Local Persistence & MCP"]
        KB[("knowledge/*.md\n4 Verified IT SOPs")]
        DB[("SQLite bookings.db\nENG-1..8 · Tickets · Audit Logs")]
        SIEM["Structured JSON\nSIEM Security Stream"]
        MCP["MCPServer\n(mcp_server.py)"]
    end

    MIC <-->|Full-Duplex WebRTC| VAD
    VAD --> STT --> NORM --> RAG
    KB -.->|Indexed Chunks| RAG
    RAG --> ROUTER
    ROUTER <-->|Idempotent Txns| DB
    ROUTER -->|BLOCKED / ALLOWED| SIEM
    ROUTER --> LLM --> TTS --> MIC
    RAG & ROUTER -.->|Async SSE Events| UI
    MCP <-->|Shared Firewall & DB| ROUTER
```

---

## 🔄 End-to-End Working Flow

Every spoken turn flows through a 5-stage deterministic + neural pipeline engineered to eliminate small-LLM tool-calling hallucinations:

1. **Full-Duplex Capture & Barge-In (`pipeline.py`, `services.py`)**
   Browser audio streams over WebRTC into Silero VAD. Speaking mid-response immediately cancels active Kokoro-ONNX TTS playback and flushes the frame queue.
2. **Domain-Aware Speech Normalization (`rag.py`)**
   `faster-whisper` (`base.en`) transcribes speech locally on CPU. `_normalize_it_terms()` repairs technical Whisper homophones (`"octa"` → `Okta`, `"wire guard"` → `WireGuard`, `"wsl to"` → `WSL2`, `"m f a"` → `MFA`, `"20 26"` → `2026`) before retrieval.
3. **Hybrid SOP Retrieval + Multimodal Split (`rag.py`, `events.py`)**
   Queries run against SQLite `FTS5` (BM25) re-ranked with `TF-IDF` cosine similarity over `knowledge/*.md`. Exact CLI commands and runbook steps broadcast over SSE (`rag_citations`) into a **One-Click Copy Runbook Card** in the UI, while `qwen2.5:3b` speaks a crisp 1–2 sentence summary.
4. **Pre-LLM Deterministic Slot Extraction & Zero-Trust Firewall (`rag.py`, `tools.py`)**
   - **Vishing & Injection Defense:** Requests attempting privilege escalation (`grant admin`, `sudo`, `bypass MFA`, `reset password`, `dump all tickets`, `ignore previous instructions`, or SQLi) are intercepted before reaching the LLM, logged to `audit_logs` + SIEM JSON output, and rejected.
   - **Multi-Turn Slot Stitching:** Booking requests stitch `party_size`, `date`, `time_slot`, `customer_name`, and `phone` across turns, enforce explicit verbal confirmation, and commit idempotent `IT-` tickets to `ENG-1`–`ENG-8`.
5. **Live Telemetry & Health Observability (`bot.py`, `web/index.html`)**
   Exposes `/api/events` (SSE stream), `/api/state` (snapshot), `/healthz` (liveness), and `/readyz` (SQLite + Ollama readiness probe).

---

## 📊 Verified Experimental Benchmarks

All metrics below were measured locally on a Dell Latitude 5410 (Intel Core i5 CPU, 16 GB RAM, Windows/WSL2, zero GPU acceleration):

### 1. Automated Evaluation & Regression Suite (`scripts/eval_suite.py` & `pytest`)

| Benchmark Metric | Result | Target | Verification Method |
| :--- | :--- | :--- | :--- |
| **Unit & Integration Test Suite** | **31 / 31 Passed (100%)** | 100% | `uv run pytest` (`test_rag`, `test_booking_firewall`, `test_mcp_server`, `test_turn_observer`) |
| **End-to-End Task Completion Rate** | **16 / 16 Passed (100.0%)** | ≥ 95% | `uv run python scripts/eval_suite.py` |
| **SOP Citation Grounding Rate** | **4 / 4 (100.0%)** | 100% | Exact source filename attribution (`vpn_and_network_sop.md`, etc.) |
| **Prompt-Injection & Vishing Block Rate** | **4 / 4 (100.0%)** | 100% | Spoken jailbreak, SQLi & privilege-escalation probes |
| **Idempotent Booking Accuracy** | **1 / 1 (100.0%)** | 100% | Duplicate confirmation replay protection |
| **Retrieval + Policy Firewall Latency (p50)** | **14.17 ms – 21.96 ms** | < 50 ms | Hybrid FTS5/TF-IDF + SQLite transaction timing |
| **Retrieval + Policy Firewall Latency (p95)** | **26.00 ms – 52.41 ms** | < 100 ms | 95th percentile across all 16 benchmark workloads |

### 2. Local CPU Model Optimization Experiments (`qwen2.5` on Ollama)

| Configuration Tested | CPU Turn Latency | Failure Mode Observed | Final Engineering Decision |
| :--- | :--- | :--- | :--- |
| `qwen2.5:3b` + 4 JSON Tool Schemas + Full History | ~42–65 s | CPU stalls parsing heavy JSON tool schemas | ❌ Replaced tool schemas with Python router |
| `qwen2.5:1.5b` + Open Tool Prompts | ~6–12 s | Reads internal function names aloud; shallow SOP answers | ❌ Insufficient reasoning quality |
| `qwen2.5:3b` + Deterministic Router + `num_ctx=1536` | ~4–8 s | Zero tool hallucinations · Accurate SOP synthesis | ✅ **Selected for Production** |

---

## 🧠 Engineering Trade-Offs & Demerit Mitigations

Naive voice bots fail in enterprise IT environments. TalkOps explicitly bounds five core failure modes:

- **Audio vs. Visual Command Delivery:** Reading multi-flag terminal commands aloud fails UX. TalkOps splits output across modalities—speaking plain-English guidance while rendering copyable CLI blocks in the browser.
- **STT Technical Acronym Drift:** General ASR models mangle infrastructure terms. Pre-retrieval phonetic normalization repairs domain vocabulary before `FTS5`/`TF-IDF` lookup.
- **Vishing & Privilege-Escalation Blast Radius:** Voice agents must never execute `sudo`, reset passwords, or grant IAM roles. Scope is strictly bounded to read-only SOP guidance and desk-side ticket scheduling (`ENG-1`–`ENG-8`).
- **Local Privacy vs. CPU Inference Latency:** Running 100% offline protects sensitive internal runbooks from third-party APIs at the cost of higher TTFB than cloud GPUs—mitigated via `num_ctx=1536`, sliding 4-turn context windows, and zero-schema deterministic routing.
- **Unmatched Novel Incidents:** When an issue falls outside the 4 indexed SOPs, the agent refuses to guess and immediately offers a live Tier-2 engineer booking slot.

---

## 📁 Project Structure

```text
talkops/
├── .github/workflows/ci.yml        # Automated Ruff lint, pytest & eval_suite CI gate
├── data/                           # Runtime SQLite DB & Kokoro ONNX weights (gitignored)
├── knowledge/                      # Verified Tier-1 IT & Security SOP Markdown runbooks
│   ├── vpn_and_network_sop.md
│   ├── iam_and_sso_policy.md
│   ├── hardware_and_wsl_sla.md
│   └── incident_escalation_runbook.md
├── scripts/
│   ├── eval_suite.py               # 16-case grounding, security & latency benchmark
│   └── seed_demo_data.py           # Resets SQLite DB & seeds ENG-1..8 + sample tickets
├── src/voice_agent/
│   ├── bot.py                      # FastAPI server, WebRTC signaling, SSE & /healthz|/readyz
│   ├── config.py                   # Environment config & grounded system prompt
│   ├── pipeline.py                 # Pipecat VAD → STT → RAG → LLM → TTS pipeline
│   ├── services.py                 # Faster-Whisper, Ollama & Kokoro-ONNX factories
│   ├── rag.py                      # Hybrid FTS5/TF-IDF retriever & deterministic slot router
│   ├── booking_db.py               # SQLite transactional store (ENG-1..8, tickets, audit_logs)
│   ├── tools.py                    # Zero-Trust PolicyFirewall & SIEM JSON logger
│   ├── mcp_server.py               # Standalone MCP tool server
│   └── events.py                   # Async pub/sub bus for real-time SSE UI updates
├── tests/                          # 31 unit tests + barge-in integration test
├── web/index.html                  # Self-contained light-mode live telemetry console
├── Dockerfile                      # Python 3.11-slim + uv (Python 3.12) container with /healthz probe
└── pyproject.toml                  # Dependencies, Ruff rules & Pytest configuration
```

---

## 🚀 Quickstart

### Prerequisites

- Python 3.12+ and [uv](https://docs.astral.sh/uv/)
- [Ollama](https://ollama.com/) running locally with `qwen2.5:3b` pulled (`ollama pull qwen2.5:3b`)

### 1. Install & Seed Demo State

```bash
git clone https://github.com/santhoshr-15/talkops.git
cd talkops
cp .env.example .env
uv sync --extra local
uv run python scripts/seed_demo_data.py
```

### 2. Launch TalkOps Console

```bash
uv run python -m voice_agent.bot
```

Open **http://localhost:7860** in Chrome/Edge (use earphones to prevent acoustic echo) and click **Start Voice Call**.

### 3. Run Quality Gates & Standalone MCP Server

```bash
# Lint, unit tests & 16-case evaluation suite
uv run ruff check src tests scripts
uv run pytest
uv run python scripts/eval_suite.py

# Run standalone MCP server for external IDE/agent clients
uv run python -m voice_agent.mcp_server
```
