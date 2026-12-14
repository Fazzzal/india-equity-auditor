---
title: India Equity Research Auditor
emoji: 📊
colorFrom: blue
colorTo: green
sdk: docker
app_port: 8501
---

# 🇮🇳 Agentic Indian Equity Research & Filing Auditor

A stateful multi-agent system that audits NSE-listed Indian companies by combining deterministic financial calculations (**yfinance + DuckDB**) with page-cited qualitative analysis from official **NSE Annual Report PDFs**, verified by an automated **Critic** loop and exposed via a **Model Context Protocol (MCP)** server.

## Architecture

1. **Planner (`gemini-3.5-flash-lite`)**: Extracts NSE ticker symbols and Annual Report search keywords via Pydantic structured outputs.
2. **Quant Node (`yfinance` + `DuckDB`)**: Pulls multi-year statements in INR Crores and computes YoY growth, operating/net margins, and debt-to-equity deterministically in SQL so the LLM never performs arithmetic in text.
3. **Filing Analyst (`nsepython` + `PyMuPDF`)**: Fetches and caches official NSE Annual Report PDFs and retrieves keyword-matched excerpts with exact page numbers.
4. **Synthesizer (`gemini-3.5-flash-lite` with `gemini-3.8-flash` failover)**: Drafts a cited equity brief strictly grounded in tool outputs.
5. **Critic (`gemini-3.5-flash-lite`)**: Audits every number and `[Page X]` citation against raw graph state, routing back for revision if any discrepancy is detected.

## Automated Evaluation Results

Evaluated on real FY2023–FY2026 NSE filings and DuckDB ground-truth metrics (`evals/run_eval.py`):

| Test Case | Critic Approved | Numeric Recall | Citation Precision | Revisions | Latency |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `tcs_margins` | True | 100.0% | 100.0% | 1 | 12.9s |
| `infy_ai_strategy` | True | 100.0% | 100.0% | 1 | 12.6s |
| `tcs_vs_infy` | True | 100.0% | 100.0% | 1 | 9.9s |

## Quickstart

```bash
git clone [https://github.com/](https://github.com/)<your-username>/india-equity-auditor.git
cd india-equity-auditor
pip install -r requirements.txt
echo "GOOGLE_API_KEY=your_key_here" > .env

# Run Streamlit UI
streamlit run app.py

# Run MCP Server (stdio)
python mcp_server/server.py

# Run Evaluation Benchmark
python evals/run_eval.py