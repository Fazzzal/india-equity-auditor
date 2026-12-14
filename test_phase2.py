from agents.graph import build_equity_graph

if __name__ == "__main__":
    app = build_equity_graph()

    query = (
        "Analyze TCS's revenue growth and operating margin trend from FY2023 to FY2026, "
        "and highlight the key business risks and AI strategy mentioned in its latest Annual Report."
    )

    result = app.invoke({"query": query})

    print("\n" + "=" * 60)
    print(f"FINAL STATUS | Approved: {result['is_approved']} | Revisions: {result['revision_count']}")
    print("=" * 60)
    print(result["draft_report"])