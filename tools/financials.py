import duckdb
import pandas as pd
import yfinance as yf


def _first_valid(df: pd.DataFrame, candidates: list[str], col) -> float | None:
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
    Fetch multi-year annual financials for any global Yahoo Finance ticker
    (e.g., 'TCS.NS', 'ACN', 'SAP.DE', 'AZN.L', '7203.T') and compute ratios in DuckDB.
    """
    ticker_str = symbol.strip().upper()
    ticker = yf.Ticker(ticker_str)

    inc = ticker.income_stmt
    bs = ticker.balance_sheet

    if inc is None or inc.empty:
        return {"error": f"No income statement data found for {ticker_str}"}

    # Detect reporting currency (defaults to INR for .NS/.BO, USD otherwise)
    default_ccy = "INR" if ticker_str.endswith((".NS", ".BO")) else "USD"
    try:
        currency = ticker.info.get("financialCurrency") or default_ccy
    except Exception:
        currency = default_ccy

    # Scale INR to Crores (1e7); scale other global currencies to Millions (1e6)
    scale = 1e7 if currency == "INR" else 1e6
    unit_label = "INR Crores" if currency == "INR" else f"{currency} Millions"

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
            "revenue": round(rev / scale, 2) if rev is not None else None,
            "operating_income": round(ebit / scale, 2) if ebit is not None else None,
            "net_income": round(net / scale, 2) if net is not None else None,
            "total_debt": round(debt / scale, 2) if debt is not None else None,
            "equity": round(equity / scale, 2) if equity is not None else None,
        })

    df = pd.DataFrame(rows).sort_values("fy")

    con = duckdb.connect()
    query = """
        SELECT
            fy,
            revenue,
            ROUND(
                (revenue - LAG(revenue) OVER (ORDER BY fy))
                / NULLIF(LAG(revenue) OVER (ORDER BY fy), 0) * 100, 2
            ) AS revenue_yoy_pct,
            net_income,
            ROUND(operating_income / NULLIF(revenue, 0) * 100, 2) AS op_margin_pct,
            ROUND(net_income / NULLIF(revenue, 0) * 100, 2) AS net_margin_pct,
            ROUND(total_debt / NULLIF(equity, 0), 2) AS debt_to_equity
        FROM df
        ORDER BY fy DESC
    """
    metrics_df = con.execute(query).df()
    con.close()

    clean_records = [
        {k: (None if pd.isna(v) else v) for k, v in rec.items()}
        for rec in metrics_df.to_dict(orient="records")
    ]

    return {
        "symbol": ticker_str,
        "unit": unit_label,
        "annual_metrics": clean_records,
    }