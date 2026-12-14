from typing import TypedDict


class AgentState(TypedDict):
    query: str
    symbols: list[str]
    keywords: list[str]
    financial_data: dict
    filing_excerpts: dict
    draft_report: str
    critic_feedback: str
    is_approved: bool
    revision_count: int