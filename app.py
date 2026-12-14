import os
import pandas as pd
import streamlit as st
from agents.graph import build_equity_graph

try:
    if "GOOGLE_API_KEY" in st.secrets:
        os.environ["GOOGLE_API_KEY"] = st.secrets["GOOGLE_API_KEY"]
except Exception:
    pass

st.set_page_config(
    page_title="India Equity Research & Filing Auditor",
    page_icon="📊",
    layout="wide",
)


@st.cache_resource
def load_graph():
    return build_equity_graph()


st.title("🇮🇳 Agentic Indian Equity Research & Filing Auditor")
st.caption("LangGraph + DuckDB Deterministic Math + NSE Annual Reports + Critic Verification")

# --- Sidebar: Presets & Custom PDF Upload ---
with st.sidebar:
    st.header("Quick Demo Queries")
    presets = [
        "Analyze TCS's revenue growth and operating margin trend from FY2023 to FY2026, and highlight its AI strategy and risks.",
        "Summarize Infosys's revenue YoY growth, net margin, and AI priorities from its latest Annual Report.",
        "Compare TCS.NS and Accenture (ACN) operating margins and debt-to-equity ratios over the last 3 fiscal years, citing their filings.",
    ]
    selected_preset = st.selectbox("Choose a sample query:", ["Custom query..."] + presets)

    st.divider()
    st.header("Upload Annual Report PDF")
    st.caption("Optional: upload an Indian or international Annual Report PDF.")
    upload_symbol = st.text_input("Full Ticker (e.g., RELIANCE.NS, SAP.DE, AZN.L)").strip().upper()
    uploaded_pdf = st.file_uploader("Upload PDF", type=["pdf"])

    if uploaded_pdf and upload_symbol:
        os.makedirs(os.path.join("data", "reports"), exist_ok=True)
        save_path = os.path.join("data", "reports", f"{upload_symbol}_latest.pdf")
        with open(save_path, "wb") as f:
            f.write(uploaded_pdf.getbuffer())
        st.success(f"Cached {upload_symbol}_latest.pdf for auditing.")

# --- Main Query Input ---
default_query = "" if selected_preset == "Custom query..." else selected_preset
query = st.text_area("Enter your equity research question:", value=default_query, height=90)
run_btn = st.button("Run Agentic Audit", type="primary", use_container_width=True)

if run_btn and query.strip():
    graph = load_graph()
    final_state = {"query": query}

    # Stream LangGraph node updates live inside st.status
    with st.status("Running multi-agent workflow...", expanded=True) as status:
        for event in graph.stream({"query": query}, stream_mode="updates"):
            for node_name, node_output in event.items():
                final_state.update(node_output)

                if node_name == "planner":
                    st.write(
                        f"**[Planner]** Tickers: `{node_output.get('symbols')}` | "
                        f"Keywords: `{node_output.get('keywords')}`"
                    )
                elif node_name == "quant":
                    st.write(f"**[Quant]** Computed deterministic DuckDB metrics for `{list(node_output.get('financial_data', {}).keys())}`")
                elif node_name == "filing_analyst":
                    excerpts = node_output.get("filing_excerpts", {})
                    counts = {k: len(v) if isinstance(v, list) else 0 for k, v in excerpts.items()}
                    st.write(f"**[Filing Analyst]** Extracted page-cited Annual Report excerpts: `{counts}`")
                elif node_name == "synthesizer":
                    st.write(f"**[Synthesizer]** Drafted equity brief (revision `{node_output.get('revision_count')}`)")
                elif node_name == "critic":
                    approved = node_output.get("is_approved")
                    badge = "Approved" if approved else "Revision Requested"
                    st.write(f"**[Critic]** Audit verdict: **{badge}** — {node_output.get('critic_feedback')}")

        status.update(label="Agentic audit complete!", state="complete", expanded=False)

    # --- Output Tabs ---
    tab_brief, tab_data, tab_audit = st.tabs(
        ["Equity Research Brief", "Verified DuckDB Financials", "Audit & Source Citations"]
    )

    with tab_brief:
        if final_state.get("is_approved"):
            st.success(f"Critic Verified | Revisions: {final_state.get('revision_count', 1)}")
        else:
            st.warning(f"Completed after max revisions ({final_state.get('revision_count', 0)})")
        st.markdown(final_state.get("draft_report", "No report generated."))

    with tab_data:
        for sym, payload in final_state.get("financial_data", {}).items():
            st.subheader(f"{payload.get('symbol', sym)} ({payload.get('unit', 'N/A')})")
            rows = payload.get("annual_metrics", [])
            if rows:
                df = pd.DataFrame(rows).sort_values("fy")
                st.dataframe(df, use_container_width=True, hide_index=True)
                if "revenue" in df.columns and df["revenue"].notna().any():
                    st.bar_chart(df.set_index("fy")["revenue"])

    with tab_audit:
        st.subheader("Critic Verdict")
        st.write(final_state.get("critic_feedback", "N/A"))
        st.subheader("Retrieved Annual Report Pages")
        for sym, items in final_state.get("filing_excerpts", {}).items():
            st.markdown(f"**{sym}**")
            if isinstance(items, list):
                for item in items:
                    if "page" in item:
                        with st.expander(f"Page {item['page']} (Keyword Score: {item.get('score', 0)})"):
                            st.text(item.get("text", ""))
                    elif "section" in item:
                        with st.expander(f"{item['section']} (Filed: {item.get('filing_date', 'N/A')})"):
                            st.text(item.get("text", ""))
                    else:
                        st.warning(item.get("error", str(item)))