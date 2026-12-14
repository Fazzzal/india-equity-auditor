import json
import os
from typing import Literal
import time

from dotenv import load_dotenv
from google.genai._gaos.types.interactions import thinkinglevel
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from agents.state import AgentState
from tools.filings import (
    download_annual_report,
    extract_relevant_pages,
    extract_us_sec_10k,
    list_nse_annual_reports,
)
from tools.financials import get_financial_metrics

load_dotenv()

FAST_MODEL = "gemini-3.5-flash-lite"
SYNTH_MODEL = "gemini-3.5-flash-lite"  # Fast synthesis; swap to gemini-3.8-flash when latency is low
FALLBACK_MODEL = "gemini-3.8-flash"

fast_llm = ChatGoogleGenerativeAI(
    model=FAST_MODEL,
    thinking_level="minimal",
    timeout=60,
    max_retries=2,
)

primary_synth_llm = ChatGoogleGenerativeAI(
    model=SYNTH_MODEL,
    thinking_level="low",
    timeout=120,
    max_retries=2,
)

fallback_synth_llm = ChatGoogleGenerativeAI(
    model=FALLBACK_MODEL,
    thinking_level="low",
    timeout=180,
    max_retries=1,
)

# Automatic model failover if the primary model hits 504 or 429
synth_llm = primary_synth_llm.with_fallbacks([fallback_synth_llm])

def _extract_text(content) -> str:
    """Normalize Gemini string or structured block content into plain Markdown."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            block.get("text", "")
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        )
    return str(content)

# --- Pydantic Schemas for Structured Output ---

class ResearchPlan(BaseModel):
    symbols: list[str] = Field(
        description=(
            "Full Yahoo Finance ticker symbols with exchange suffix where required: "
            "'.NS' or '.BO' for India (e.g., 'TCS.NS', 'INFY.NS'), no suffix for US "
            "(e.g., 'ACN', 'NVDA', 'AAPL'), '.L' for UK, '.DE' for Germany, '.T' for Japan."
        )
    )
    keywords: list[str] = Field(
        description="3 to 5 keywords to locate relevant sections in Annual Report PDFs."
    )


class CriticVerdict(BaseModel):
    approved: bool = Field(
        description=(
            "True ONLY if every number and currency unit matches financial_data and "
            "every qualitative claim cites a valid [Page X] or [10-K Item 1A] / [10-K Item 7] source."
        )
    )
    feedback: str = Field(
        description="Specific list of mismatched numbers, wrong units, or invalid citations. Write 'Approved' if none."
    )


# --- Graph Nodes ---

def planner_node(state: AgentState) -> dict:
    planner = fast_llm.with_structured_output(ResearchPlan)
    plan: ResearchPlan = planner.invoke(
        f"Extract the Indian NSE ticker symbol(s) and Annual Report search keywords for this equity research query:\n\n{state['query']}"
    )
    print(f"[Planner] Symbols: {plan.symbols} | Keywords: {plan.keywords}")
    return {
        "symbols": plan.symbols,
        "keywords": plan.keywords,
        "revision_count": 0,
        "is_approved": False,
        "critic_feedback": "",
    }


def quant_node(state: AgentState) -> dict:
    results = {}
    for sym in state["symbols"]:
        print(f"[Quant] Pulling DuckDB financials for {sym}...")
        results[sym] = get_financial_metrics(sym)
    return {"financial_data": results}


def filing_analyst_node(state: AgentState) -> dict:
    excerpts = {}
    for raw_sym in state["symbols"]:
        sym = raw_sym.strip().upper()

        # 1. No dot suffix -> US SEC 10-K via edgartools
        if "." not in sym:
            print(f"[Filing Analyst] Fetching US SEC 10-K for {sym}...")
            excerpts[sym] = extract_us_sec_10k(sym)

        # 2. .NS or .BO suffix -> Indian NSE Annual Report via nsepython + PyMuPDF
        elif sym.endswith((".NS", ".BO")):
            base_sym = sym.split(".")[0]
            pdf_path = os.path.join("data", "reports", f"{base_sym}_latest.pdf")

            if not os.path.exists(pdf_path):
                try:
                    reports = list_nse_annual_reports(base_sym, limit=1)
                    if reports and reports[0].get("fileName"):
                        print(f"[Filing Analyst] Downloading NSE Annual Report for {sym}...")
                        download_annual_report(reports[0]["fileName"], pdf_path)
                except Exception as e:
                    excerpts[sym] = [{"error": f"Could not auto-download NSE PDF ({e}). Upload at {pdf_path}."}]
                    continue

            if os.path.exists(pdf_path):
                print(f"[Filing Analyst] Scanning {pdf_path} for keywords...")
                excerpts[sym] = extract_relevant_pages(pdf_path, state["keywords"], max_pages=3)
            else:
                excerpts[sym] = [{"error": f"No Annual Report PDF available at {pdf_path}."}]

        # 3. Any other international suffix (e.g., SAP.DE, AZN.L) -> Local/uploaded PDF
        else:
            pdf_path = os.path.join("data", "reports", f"{sym}_latest.pdf")
            if os.path.exists(pdf_path):
                print(f"[Filing Analyst] Scanning uploaded international report {pdf_path}...")
                excerpts[sym] = extract_relevant_pages(pdf_path, state["keywords"], max_pages=3)
            else:
                excerpts[sym] = [{
                    "error": f"No local Annual Report found for {sym}. Upload {sym}_latest.pdf in the sidebar to analyze qualitative disclosures."
                }]

    return {"filing_excerpts": excerpts}



def synthesizer_node(state: AgentState) -> dict:
    rev = state.get("revision_count", 0)
    fin_json = json.dumps(state["financial_data"], separators=(",", ":"))
    excerpts_json = json.dumps(state["filing_excerpts"], separators=(",", ":"))

    feedback_block = ""
    if state.get("critic_feedback") and not state.get("is_approved"):
        feedback_block = (
            f"\nPREVIOUS CRITIC FEEDBACK (FIX ALL ISSUES BELOW):\n"
            f"{state['critic_feedback']}\n"
        )

    prompt = f"""You are a senior global equity research analyst.
Answer the user's query using ONLY the verified data below.

STRICT RULES:
1. Never invent, round differently, or recalculate numbers. Copy exact figures from FINANCIAL DATA and always label each company with its exact `unit` (e.g., INR Crores, USD Millions, EUR Millions).
2. Cite every qualitative point using the exact source format present in FILING EXCERPTS:
   - Use [Page X] for PDF Annual Reports (e.g., [Page 42]).
   - Use [10-K Item 1A] or [10-K Item 7] for US SEC 10-K filings.
3. If a metric or filing excerpt is unavailable, state that explicitly instead of guessing.
{feedback_block}
USER QUERY:
{state['query']}

FINANCIAL DATA (DuckDB Verified):
{fin_json}

FILING EXCERPTS:
{excerpts_json}
"""
    print(f"[Synthesizer] Drafting equity brief (attempt {rev + 1}) | Prompt size: {len(prompt):,} chars...")
    t0 = time.time()
    response = synth_llm.invoke(prompt)
    print(f"[Synthesizer] Finished in {time.time() - t0:.1f}s | Usage: {response.usage_metadata}")

    return {
        "draft_report": _extract_text(response.content),
        "revision_count": rev + 1,
    }


def critic_node(state: AgentState) -> dict:
    print("[Critic] Auditing draft numbers, currency units, and citations...")
    auditor = fast_llm.with_structured_output(CriticVerdict)

    prompt = f"""You are a strict global financial compliance auditor.
Verify the DRAFT REPORT against the GROUND TRUTH data below.

CHECKLIST:
1. Every revenue, net income, margin, YoY %, and debt-to-equity figure in the draft MUST match FINANCIAL DATA and use each company's exact `unit` (e.g., INR Crores vs. USD Millions vs. EUR Millions).
2. Every qualitative filing claim MUST include a valid citation matching FILING EXCERPTS: either [Page X] (where X exists in the retrieved PDF pages) OR [10-K Item 1A] / [10-K Item 7] (when 10-K sections are present).
3. Reject if any number is fabricated, a currency unit is mislabeled, or a filing claim lacks a valid citation.

FINANCIAL DATA:
{json.dumps(state['financial_data'], separators=(",", ":"))}

FILING EXCERPTS:
{json.dumps(state['filing_excerpts'], separators=(",", ":"))}

DRAFT REPORT:
{state['draft_report']}
"""
    verdict: CriticVerdict = auditor.invoke(prompt)
    print(f"[Critic] Approved: {verdict.approved} | Feedback: {verdict.feedback}")
    return {
        "is_approved": verdict.approved,
        "critic_feedback": verdict.feedback,
    }


def route_after_critic(state: AgentState) -> Literal["synthesizer", "__end__"]:
    if state["is_approved"] or state["revision_count"] >= 2:
        return END
    return "synthesizer"


# --- Assemble Graph ---

def build_equity_graph():
    workflow = StateGraph(AgentState)

    workflow.add_node("planner", planner_node)
    workflow.add_node("quant", quant_node)
    workflow.add_node("filing_analyst", filing_analyst_node)
    workflow.add_node("synthesizer", synthesizer_node)
    workflow.add_node("critic", critic_node)

    workflow.add_edge(START, "planner")
    workflow.add_edge("planner", "quant")
    workflow.add_edge("quant", "filing_analyst")
    workflow.add_edge("filing_analyst", "synthesizer")
    workflow.add_edge("synthesizer", "critic")
    workflow.add_conditional_edges(
        "critic",
        route_after_critic,
        {"synthesizer": "synthesizer", END: END},
    )

    return workflow.compile()