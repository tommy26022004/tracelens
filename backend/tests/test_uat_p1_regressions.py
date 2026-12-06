from datetime import date
from decimal import Decimal

from app.agent.fallback_reasoning import build_fallback_five_c, build_fallback_summary
from app.agent.inventory_claims import reconcile_absence_claims, reconcile_latest_ratio_citations, reconcile_review_checks, reconcile_unverified_schedule_claims
from app.agent.nodes import ratios_node
from app.ingestion.types import AuditedFinancials, FinancialPeriod
from app.ratios.financial_ratios import compute_financial_ratios


def _financials(year: int) -> AuditedFinancials:
    period = FinancialPeriod(
        period_end=date(year, 12, 31), revenue=Decimal("100000"),
        cost_of_sales=Decimal("50000"), gross_profit=Decimal("50000"),
        operating_expenses=Decimal("20000"), ebit=Decimal("30000"),
        interest_expense=Decimal("3000"), net_profit=Decimal("20000"),
        current_assets=Decimal("80000"), non_current_assets=Decimal("100000"),
        current_liabilities=Decimal("40000"), non_current_liabilities=Decimal("60000"),
        total_equity=Decimal("100000"), cash_from_operations=Decimal("28000"),
    )
    return AuditedFinancials(
        company_name="SYNTHETIC SME", auditor="Synthetic Audit",
        financial_year_end=period.period_end, periods=[period], page_count=1,
    )


def test_ratios_and_fallback_latest_citation_ignore_upload_order() -> None:
    older = compute_financial_ratios(_financials(2023), "fin-2023")
    latest = compute_financial_ratios(_financials(2025), "fin-2025")
    allowed = ["fin-2023:period:0", "fin-2025:period:0"]
    assessment = build_fallback_five_c([], [], [older, latest], allowed)
    summary = build_fallback_summary([], [], assessment, [older, latest], allowed)
    latest_sentence = next(line for line in summary.body.splitlines() if "latest audited current ratio" in line)
    assert "[fin-2025:period:0]" in latest_sentence
    assert "fin-2023" not in latest_sentence

    state = {
        "document_ids": ["fin-2023", "fin-2025"],
        "document_kinds": {"fin-2023": "audited_financials", "fin-2025": "audited_financials"},
        "audited_financials": [_financials(2023), _financials(2025)],
        "statements": [],
    }
    result = ratios_node(state)
    assert [item["period_end"] for item in result["ratios"]["financial_ratios"]] == ["2025-12-31", "2023-12-31"]


def test_inventory_guard_corrects_false_absence_without_erasing_retrieval_gap() -> None:
    inventory = {"documents_by_kind": {"management_accounts": 4}}
    text = "The package does not contain management accounts.\n\nNo relevant excerpt was retrieved."
    corrected, changed = reconcile_absence_claims(text, inventory)
    assert changed
    assert "inventory includes management accounts" in corrected
    assert "does not contain" not in corrected
    assert "No relevant excerpt was retrieved" in corrected
    assert "\n\n" in corrected
    corrected, changed = reconcile_absence_claims(
        "The package lacks management accounts, market analysis, or risk disclosures needed for review.",
        inventory,
    )
    assert changed
    assert "inventory includes management accounts" in corrected
    assert "lacks management accounts" not in corrected
    unchanged, changed = reconcile_absence_claims(text, {"documents_by_kind": {"management_accounts": 0}})
    assert not changed
    assert unchanged == text


def test_inventory_guard_distinguishes_retrieval_gap_from_missing_upload() -> None:
    inventory = {"documents_by_kind": {"management_accounts": 4}}
    corrected, changed = reconcile_absence_claims(
        "The retrieved set does not contain management accounts, industry risk analyses, or operating conditions.",
        inventory,
    )
    assert changed
    assert "package contains 4 management accounts documents" in corrected
    assert "no relevant excerpt was retrieved" in corrected
    assert "retrieved set does not contain management accounts" not in corrected

    corrected, changed = reconcile_absence_claims(
        "Collateral and condition documents missing.",
        {"documents_by_kind": {"facility_statement": 2, "management_accounts": 4}},
    )
    assert changed
    assert "includes facility statements and management accounts" in corrected
    assert "documents missing" not in corrected


def test_latest_claim_guard_replaces_wrong_year_citation() -> None:
    older = compute_financial_ratios(_financials(2023), "fin-2023")
    latest = compute_financial_ratios(_financials(2025), "fin-2025")
    corrected, changed = reconcile_latest_ratio_citations(
        "The latest audited current ratio is 2.0 [fin-2023:period:0].",
        [older, latest], ["fin-2023:period:0", "fin-2025:period:0"],
    )
    assert changed
    assert "2025-12-31" in corrected
    assert "[fin-2025:period:0]" in corrected
    assert "fin-2023" not in corrected


def test_unverified_schedule_is_not_claimed_absent() -> None:
    corrected, changed = reconcile_unverified_schedule_claims(
        "Debt-service schedules are absent from the package."
    )
    assert changed
    assert "not identified in the structured evidence" in corrected
    assert "are absent" not in corrected
    corrected, changed = reconcile_unverified_schedule_claims(
        "Capacity: debt‑service schedule missing [facility:page:0]."
    )
    assert changed
    assert "schedule missing" not in corrected
    corrected, changed = reconcile_unverified_schedule_claims(
        "No repayment schedule is present [facility:page:0]."
    )
    assert changed
    assert "No repayment schedule" not in corrected
    qualified = "A verified repayment schedule is not available for DSR."
    corrected, changed = reconcile_unverified_schedule_claims(qualified)
    assert not changed
    assert corrected == qualified


def test_supplied_management_accounts_are_not_requested_again() -> None:
    checks = ["Request management accounts, industry analysis, and covenant terms."]
    updated = reconcile_review_checks(checks, {"documents_by_kind": {"management_accounts": 4}})
    assert updated == ["Review the supplied management accounts, industry analysis, and covenant terms."]
