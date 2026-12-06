"""End-to-end generation and extraction test for a realistic package."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from app.ingestion.extractor import extract_bank_statement
from app.ingestion.financials_extractor import extract_audited_financials
from app.ingestion.parser import parse_pdf
from app.ingestion.ssm_extractor import extract_ssm_registration
from app.ingestion.tax_extractor import extract_tax_return
from scripts.generate_realistic_packages import generate_realistic_package


@pytest.fixture(scope="module")
def realistic_package(tmp_path_factory: pytest.TempPathFactory) -> Path:
    output = tmp_path_factory.mktemp("realistic_package")
    generate_realistic_package(output)
    return output


def test_realistic_package_has_expected_workload(realistic_package: Path) -> None:
    pdfs = list(realistic_package.rglob("*.pdf"))
    assert len(pdfs) == 32

    import pymupdf

    total_pages = 0
    for pdf_path in pdfs:
        with pymupdf.open(pdf_path) as document:
            total_pages += document.page_count
    assert total_pages == 337


def test_core_documents_remain_extractable(realistic_package: Path) -> None:
    bank = extract_bank_statement(
        parse_pdf(realistic_package / "bank/operating_account/statement_2025_01.pdf")
    )
    financials = extract_audited_financials(
        parse_pdf(realistic_package / "audited/audited_financials_2025.pdf")
    )
    ssm = extract_ssm_registration(parse_pdf(realistic_package / "ssm/ssm_registration.pdf"))
    tax = extract_tax_return(parse_pdf(realistic_package / "tax/tax_return_YA2025.pdf"))

    assert len(bank.transactions) == 56
    assert financials.page_count == 40
    assert ssm.page_count == 25
    assert tax.page_count == 20
    assert ssm.incorporation_date.year < 2023


def test_financial_comparatives_match_prior_reports(realistic_package: Path) -> None:
    reports = {
        year: extract_audited_financials(
            parse_pdf(realistic_package / f"audited/audited_financials_{year}.pdf")
        )
        for year in (2023, 2024, 2025)
    }
    for year in (2024, 2025):
        current = reports[year - 1].periods[0]
        comparative = reports[year].periods[1]
        assert comparative.period_end == current.period_end
        for field in ("revenue", "ebit", "net_profit", "cash_from_operations"):
            assert getattr(comparative, field) == getattr(current, field)


def test_supporting_documents_have_distinct_relevant_content(realistic_package: Path) -> None:
    paths = sorted(
        path for folder in ("facilities", "management_accounts", "forecast")
        for path in (realistic_package / folder).glob("*.pdf")
    )
    texts = {path.name: "\n".join(page.text for page in parse_pdf(path)) for path in paths}
    assert len(texts) == 7
    assert len({hashlib.sha256(text.encode()).hexdigest() for text in texts.values()}) == 7
    assert all("Supporting item 01" not in text for text in texts.values())
    assert all("collateral" in texts[f"facility_statement_0{index}.pdf"].lower() for index in (1, 2))
    assert "Machinery charge" in parse_pdf(realistic_package / "facilities/facility_statement_01.pdf")[0].text
    assert all("customer concentration" in texts[f"management_accounts_0{index}.pdf"].lower() for index in range(1, 5))
    assert "Projected customer receipts" in texts["cash_flow_forecast_01.pdf"]
