import json
from tools.financials import get_financial_metrics
from tools.filings import list_nse_annual_reports

if __name__ == "__main__":
    print("--- 1. Testing DuckDB Financial Engine (TCS.NS) ---")
    tcs_metrics = get_financial_metrics("TCS")
    print(json.dumps(tcs_metrics, indent=2))

    print("\n--- 2. Testing NSE Annual Report Links (TCS) ---")
    try:
        reports = list_nse_annual_reports("TCS", limit=2)
        print(json.dumps(reports, indent=2))
    except Exception as e:
        print(f"NSE live fetch skipped/blocked ({e}). Use a local PDF in data/reports/ instead.")