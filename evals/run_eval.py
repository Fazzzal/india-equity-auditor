import json
import os
import re
import sys
import time

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from agents.graph import build_equity_graph

EVAL_CASES = [
    {
        "id": "tcs_margins",
        "query": "Analyze TCS.NS revenue in INR Crores and operating margin trend over the last 3 fiscal years, plus key business risks from its Annual Report.",
        "expected_keys": ["revenue", "op_margin_pct"],
    },
    {
        "id": "infy_ai_strategy",
        "query": "Summarize INFY.NS revenue YoY growth, net margin, and AI or digital transformation priorities from its Annual Report.",
        "expected_keys": ["revenue_yoy_pct", "net_margin_pct"],
    },
    {
        "id": "tcs_vs_acn_global",
        "query": "Compare TCS.NS and Accenture (ACN) operating margins and debt-to-equity ratios over the last 3 fiscal years, citing their filings.",
        "expected_keys": ["op_margin_pct", "debt_to_equity"],
    },
]


def _number_in_text(val: float, clean_text: str) -> bool:
    candidates = {str(val), f"{val:g}", f"{val:.2f}"}
    if val == int(val):
        candidates.add(str(int(val)))
    return any(c in clean_text for c in candidates)


def score_report(result: dict, expected_keys: list[str]) -> dict:
    report = result.get("draft_report", "")
    clean_report = report.replace(",", "")
    fin_data = result.get("financial_data", {})
    excerpts = result.get("filing_excerpts", {})

    # 1. Numeric recall across latest 2 FYs for requested metrics
    expected_nums = []
    for sym_data in fin_data.values():
        for row in sym_data.get("annual_metrics", [])[:2]:
            for key in expected_keys:
                val = row.get(key)
                if val is not None:
                    expected_nums.append(float(val))

    matched_nums = [n for n in expected_nums if _number_in_text(n, clean_report)]
    num_recall = round(len(matched_nums) / len(expected_nums) * 100, 1) if expected_nums else 0.0

    # 2. Citation precision across both PDF [Page X] and US [10-K Item ...] formats
    valid_sources = set()
    for items in excerpts.values():
        if isinstance(items, list):
            for item in items:
                if isinstance(item, dict):
                    if "page" in item:
                        valid_sources.add(f"page {item['page']}")
                    if "section" in item:
                        valid_sources.add(item["section"].lower())

    cited_pages = [f"page {p}" for p in re.findall(r"(?i)Page\s+(\d+)", report)]
    cited_10k = [s.lower() for s in re.findall(r"(?i)(10-K\s+Item\s+\d+[A-Z]?)", report)]
    all_citations = cited_pages + cited_10k

    valid_hits = [c for c in all_citations if c in valid_sources]
    citation_precision = (
        round(len(valid_hits) / len(all_citations) * 100, 1) if all_citations else 0.0
    )

    return {
        "critic_approved": result.get("is_approved", False),
        "revisions": result.get("revision_count", 0),
        "numeric_recall_pct": num_recall,
        "citation_precision_pct": citation_precision,
        "citations_found": len(all_citations),
    }


if __name__ == "__main__":
    print("Initializing Global Equity Research Eval Suite...", flush=True)
    app = build_equity_graph()
    summary = []

    for case in EVAL_CASES:
        print(f"\nRunning eval [{case['id']}]...", flush=True)
        start = time.time()
        output = app.invoke({"query": case["query"]})
        elapsed = round(time.time() - start, 1)

        metrics = score_report(output, case["expected_keys"])
        metrics["case_id"] = case["id"]
        metrics["latency_sec"] = elapsed
        summary.append(metrics)

        time.sleep(10)

    os.makedirs("evals", exist_ok=True)
    with open("evals/benchmark_results.json", "w") as f:
        json.dump(summary, f, indent=2)

    print("\n### Benchmark Results (Copy to GitHub README)\n")
    print("| Test Case | Critic Approved | Numeric Recall | Citation Precision | Revisions | Latency |")
    print("| :--- | :---: | :---: | :---: | :---: | :---: |")
    for r in summary:
        print(
            f"| `{r['case_id']}` | {r['critic_approved']} | {r['numeric_recall_pct']}% "
            f"| {r['citation_precision_pct']}% | {r['revisions']} | {r['latency_sec']}s |"
        )