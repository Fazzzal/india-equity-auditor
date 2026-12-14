import duckdb
import pandas as pd
import yfinance as yf


def _first_valid(df: pd.DataFrame, candidates: list[str], col) -> float | None:
    """Return the first non-null value matching any candidate row label."""
    if df is None or df.empty or col not in df.columns:
        return None
    for label in candidates:
        if label in df.index:
            val = df.loc[label, col]
            if pd.notna(val):
                return float(val)
    return None


def get_financial_metrics(symbol: str) -> dict:
    """
    Fetch multi-year annual financials for an NSE symbol (e.g., 'TCS' or 'TCS.NS')
    and compute deterministic metrics in INR Crores using DuckDB.
    """
    ticker_str = symbol.upper() if symbol.upper().endswith((".NS", ".BO")) else f"{symbol.upper()}.NS"
    ticker = yf.Ticker(ticker_str)

    inc = ticker.income_stmt
    bs = ticker.balance_sheet

    if inc is None or inc.empty:
        return {"error": f"No income statement data found for {ticker_str}"}

    rows = []
    for col in inc.columns:
        fy = str(col.year)
        rev = _first_valid(
            inc,
            ["Total Revenue", "Operating Revenue", "Revenue", "Total Operating Revenue"],
            col,
        )
        ebit = _first_valid(
            inc,
            ["Operating Income", "Total Operating Income As Reported", "EBIT"],
            col,
        )
        net = _first_valid(
            inc,
            ["Net Income", "Net Income Common Stockholders", "Net Income Continuous Operations"],
            col,
        )
        debt = _first_valid(bs, ["Total Debt", "Long Term Debt And Capital Lease Obligation"], col)
        equity = _first_valid(bs, ["Stockholders Equity", "Common Stock Equity"], col)

        rows.append({
            "fy": fy,
            "revenue_cr": round(rev / 1e7, 2) if rev is not None else None,
            "operating_income_cr": round(ebit / 1e7, 2) if ebit is not None else None,
            "net_income_cr": round(net / 1e7, 2) if net is not None else None,
            "total_debt_cr": round(debt / 1e7, 2) if debt is not None else None,
            "equity_cr": round(equity / 1e7, 2) if equity is not None else None,
        })

    df = pd.DataFrame(rows).sort_values("fy")

    con = duckdb.connect()
    query = """
        SELECT
            fy,
            revenue_cr,
            ROUND(
                (revenue_cr - LAG(revenue_cr) OVER (ORDER BY fy))
                / NULLIF(LAG(revenue_cr) OVER (ORDER BY fy), 0) * 100, 2
            ) AS revenue_yoy_pct,
            net_income_cr,
            ROUND(operating_income_cr / NULLIF(revenue_cr, 0) * 100, 2) AS op_margin_pct,
            ROUND(net_income_cr / NULLIF(revenue_cr, 0) * 100, 2) AS net_margin_pct,
            ROUND(total_debt_cr / NULLIF(equity_cr, 0), 2) AS debt_to_equity
        FROM df
        ORDER BY fy DESC
    """
    metrics_df = con.execute(query).df()
    con.close()

    # Convert pandas NaN to Python None for strict JSON / LLM compatibility
    clean_records = [
        {k: (None if pd.isna(v) else v) for k, v in rec.items()}
        for rec in metrics_df.to_dict(orient="records")
    ]

    result = {
        "symbol": ticker_str,
        "currency": "INR Crores",
        "annual_metrics": clean_records,
    }

    # Helpful debug hint if revenue is still missing for an edge-case ticker
    if all(r["revenue_cr"] is None for r in clean_records):
        result["debug_income_stmt_rows"] = list(inc.index)

    return result