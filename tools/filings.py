import os
import pymupdf
import requests
from nsepython import nse_annual_reports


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
    max_pages: int = 6,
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