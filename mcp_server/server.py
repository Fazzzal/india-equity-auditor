import os
import sys

# Ensure project root is importable when launched via stdio
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from mcp.server.mcpserver import MCPServer
from tools.filings import (
    download_annual_report,
    extract_relevant_pages,
    extract_us_sec_10k,
    list_nse_annual_reports,
)
from tools.financials import get_financial_metrics

mcp = MCPServer("india-equity-auditor")


@mcp.tool()
def fetch_us_sec_10k(symbol: str, max_chars: int = 3000) -> list[dict]:
    """Fetch Risk Factors (Item 1A) and MD&A (Item 7) from a US company's latest SEC 10-K."""
    return extract_us_sec_10k(symbol, max_chars=max_chars)

@mcp.tool()
def fetch_nse_financials(symbol: str) -> dict:
    """
    Fetch multi-year annual financials (Revenue, Net Income, Operating Margin,
    Net Margin, Debt-to-Equity, YoY Growth) in INR Crores for an NSE company.
    """
    return get_financial_metrics(symbol)


@mcp.tool()
def get_annual_report_links(symbol: str, limit: int = 3) -> list[dict]:
    """List recent NSE Annual Report filing dates and PDF URLs for an Indian stock."""
    return list_nse_annual_reports(symbol, limit=limit)


@mcp.tool()
def search_annual_report_pdf(symbol: str, keywords: list[str], max_pages: int = 5) -> list[dict]:
    """
    Download (if not cached) and search an Indian company's latest Annual Report PDF
    for specific keywords, returning matching excerpts with exact page numbers.
    """
    clean_symbol = symbol.upper().replace(".NS", "").replace(".BO", "")
    pdf_path = os.path.join(PROJECT_ROOT, "data", "reports", f"{clean_symbol}_latest.pdf")

    if not os.path.exists(pdf_path):
        reports = list_nse_annual_reports(clean_symbol, limit=1)
        if not reports or not reports[0].get("fileName"):
            return [{"error": f"No Annual Report URL found for {clean_symbol}"}]
        download_annual_report(reports[0]["fileName"], pdf_path)

    return extract_relevant_pages(pdf_path, keywords, max_pages=max_pages)


if __name__ == "__main__":
    mcp.run(transport="stdio")