# Global Equity Research & Filing Auditor

A stateful multi-agent AI system that audits **Indian (NSE/BSE)**, **US (SEC EDGAR)**, and **international** equities by combining deterministic financial calculations (**yfinance + DuckDB**) with source-cited qualitative analysis from official **NSE Annual Report PDFs** and **US SEC 10-K filings**. Every report is audited by an automated **Critic** verification loop, and all data/filing tools are exposed through a **Model Context Protocol (MCP v2)** server.

> **Live Demo:** `[Add your Streamlit Community Cloud URL here]`
>
> ![Streamlit Dashboard Preview](docs/screenshot.png) *(Add a screenshot of the live agent trace & DuckDB tables)*

---

## Key Features

- **Cross-Border Equity Analysis:** Compare companies across markets and currencies in a single query (e.g., `TCS.NS` in INR Crores vs. `ACN` in USD Millions) using currency-independent ratios (Operating Margin, Net Margin, YoY Growth, Debt-to-Equity).
- **Zero-Hallucination Math Engine:** Offloads all multi-year financial scaling and ratio calculations to **DuckDB SQL** so the LLM never performs arithmetic in text.
- **Automated Regulatory Filing Routing:**
  - **India (`.NS` / `.BO`):** Auto-fetches and caches official NSE Annual Report PDFs via `nsepython` and extracts keyword-matched pages with `[Page X]` citations via `PyMuPDF`.
  - **United States (NYSE / NASDAQ):** Fetches live SEC **10-K** `Item 1A` (Risk Factors) and `Item 7` (MD&A) sections via `edgartools` with `[10-K Item ...]` citations.
  - **Other Global Markets (`.DE`, `.L`, `.T`, `.TO`, `.AX`):** Computes live DuckDB financials via `yfinance` and supports custom Annual Report PDF uploads directly in the Streamlit sidebar.
- **Self-Correcting Critic Loop:** Cross-checks every figure, currency unit, and source citation against raw graph state before approving the final brief (up to 2 automated revision cycles).
- **MCP v2 Tool Server:** Exposes all financial and filing tools over `stdio` via `MCPServer`, compatible with LangGraph, Claude Desktop, and Cursor.
- **Resilient Free-Tier Inference:** Uses `gemini-3.5-flash-lite` with tuned `thinking_level` controls for fast execution (~10–21s end-to-end) and automatic failover to `gemini-3.8-flash`.

---

## Architecture

1. **Planner (`gemini-3.5-flash-lite`):** Extracts exchange-qualified Yahoo Finance tickers (`TCS.NS`, `ACN`, `SAP.DE`) and Annual Report search keywords using Pydantic structured outputs.
2. **Quant Node (`yfinance` + `DuckDB`):** Pulls multi-year statements, auto-detects reporting currency (`INR Crores` for Indian tickers; `USD`/`EUR`/`GBP` Millions for global tickers), and computes ratios deterministically in SQL.
3. **Filing Analyst (`nsepython` + `PyMuPDF` + `edgartools`):** Routes by ticker suffix to retrieve either page-numbered PDF excerpts or live US SEC 10-K sections.
4. **Synthesizer (`gemini-3.5-flash-lite` + `gemini-3.8-flash` failover):** Drafts a structured equity research brief grounded strictly in verified tool outputs.
5. **Critic (`gemini-3.5-flash-lite`):** Audits numbers, currency units, and citations against raw graph state, routing back to the Synthesizer if any discrepancy is found.

---

## Automated Evaluation Results

Evaluated against real FY2023–FY2026 NSE Annual Reports, US SEC 10-K filings, and DuckDB ground-truth metrics (`python evals/run_eval.py`):

| Test Case | Scope | Critic Approved | Numeric Recall | Citation Precision | Revisions | Latency |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `tcs_margins` | India (`TCS.NS`) | True | 100.0% | 100.0% | 1 | 9.7s |
| `infy_ai_strategy` | India (`INFY.NS`) | True | 100.0% | 100.0% | 1 | 15.8s |
| `tcs_vs_acn_global` | Cross-Border (`TCS.NS` vs. `ACN`) | True | 100.0% | 100.0% | 1 | 20.8s |

---

## Project Structure

```text
india-equity-auditor/
├── app.py                  # Streamlit UI with live LangGraph traces & PDF upload
├── requirements.txt        # Python dependencies
├── agents/
│   ├── state.py            # LangGraph AgentState schema
│   └── graph.py            # 5-node StateGraph (Planner -> Quant -> Filing -> Synth -> Critic)
├── tools/
│   ├── financials.py       # Multi-currency yfinance + DuckDB deterministic math engine
│   └── filings.py          # NSE PDF fetcher/extractor (PyMuPDF) + US SEC 10-K (edgartools)
├── mcp_server/
│   └── server.py           # Model Context Protocol (MCP v2) stdio server
├── evals/
│   ├── run_eval.py         # Automated numeric recall & citation precision benchmark
│   └── benchmark_results.json
└── data/
    └── reports/            # Cached Annual Report PDFs (tracked via Git LFS)
