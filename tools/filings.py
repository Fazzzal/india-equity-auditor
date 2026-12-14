import os
import pymupdf
import requests
from edgar import Company, set_identity
from nsepython import nse_annual_reports

# SEC EDGAR requires a contact identity string (no API key or signup needed)
set_identity("GlobalEquityAuditor portfolio@example.com")


def list_nse_annual_reports(symbol: str, limit: int = 3) -> list[dict]:
    """Return latest Annual Report metadata and download URLs from NSE."""
    clean_symbol = symbol.upper().replace(".NS", "").replace(".BO", "")
    df = nse_annual_reports(clean_symbol)
    if df is None or df.empty:
        return []
    return df.head(limit).to_dict(orient="records")


def download_annual_report(url: str, save_path: str) -> str:
    """Download an NSE Annual Report PDF to disk using browser-like headers."""
    os.makedirs(os.path.dirname(save_path), exist_ok=True)
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://www.nseindia.com/",
    }
    resp = requests.get(url, headers=headers, timeout=60)
    resp.raise_for_status()
    with open(save_path, "wb") as f:
        f.write(resp.content)
    return save_path


def extract_relevant_pages(
    pdf_path: str,
    keywords: list[str],
    max_pages: int = 3,
) -> list[dict]:
    """
    Scan a local Annual Report PDF and return the top matching pages
    with exact page numbers so the agent can cite sources accurately.
    """
    if not os.path.exists(pdf_path):
        return [{"error": f"File not found: {pdf_path}"}]

    scored_pages = []
    with pymupdf.open(pdf_path) as doc:
        for page_num, page in enumerate(doc):
            text = page.get_text("text")
            lower_text = text.lower()
            score = sum(lower_text.count(kw.lower()) for kw in keywords)
            if score > 0:
                scored_pages.append({
                    "page": page_num + 1,
                    "score": score,
                    "text": text[:2000],
                })

    scored_pages.sort(key=lambda x: x["score"], reverse=True)
    return scored_pages[:max_pages]


def _get_10k_section(tenk, attr_name: str, item_key: str) -> str | None:
    """Safely read a TenK section via property first, falling back to item lookup."""
    val = getattr(tenk, attr_name, None)
    if val:
        return str(val)
    try:
        val = tenk[item_key]
        return str(val) if val else None
    except Exception:
        return None


def extract_us_sec_10k(symbol: str, max_chars: int = 3000) -> list[dict]:
    """
    Fetch Risk Factors (Item 1A) and MD&A (Item 7) from a US company's latest SEC 10-K.
    """
    try:
        filing = Company(symbol.upper()).latest("10-K")
        if filing is None:
            return [{"error": f"No 10-K filing found on SEC EDGAR for {symbol}"}]

        tenk = filing.obj()
        sections = []

        item_map = [
            ("10-K Item 1A", _get_10k_section(tenk, "risk_factors", "Item 1A")),
            ("10-K Item 7", _get_10k_section(tenk, "mda", "Item 7")),
        ]
        for label, content in item_map:
            if content:
                sections.append({
                    "section": label,
                    "filing_date": str(filing.filing_date),
                    "text": content[:max_chars],
                })

        return sections or [{"error": f"Could not parse 10-K sections for {symbol}"}]
    except Exception as e:
        return [{"error": f"SEC EDGAR fetch failed for {symbol}: {e}"}]