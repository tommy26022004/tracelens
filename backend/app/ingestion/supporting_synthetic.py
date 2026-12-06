"""Distinct, source-readable supporting PDFs for the extended synthetic package."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.ingestion.multi_year_financials import MultiYearCoherentFinancials
from app.ingestion.package_manifest import PackageDocumentKind
from app.ingestion.pdf_layout import LEFT, draw_key_values, draw_page_frame, draw_section, draw_title


def _rm(value: Decimal | int) -> str:
    return f"RM {value:,.2f}"


def _management_pages(quarter: int) -> list[tuple[str, list[tuple[str, str]]]]:
    revenue = [405000, 435000, 465000, 495000][quarter - 1]
    cost = [243000, 261000, 279000, 297000][quarter - 1]
    ebit = [60000, 68000, 74000, 83000][quarter - 1]
    profit = [40000, 45000, 49000, 55240][quarter - 1]
    receivables = [250000, 270000, 285000, 300000][quarter - 1]
    payables = [150000, 165000, 172000, 180000][quarter - 1]
    inventory = [150000, 160000, 170000, 180000][quarter - 1]
    cash = [140000, 160000, 180000, 200000][quarter - 1]
    customer_share = [42, 43, 44, 45][quarter - 1]
    supplier_share = [28, 30, 31, 32][quarter - 1]
    period = f"FY2025 Q{quarter}"
    return [
        ("Quarterly performance", [("Period", period), ("Revenue", _rm(revenue)), ("Cost of sales", _rm(cost)), ("EBIT", _rm(ebit)), ("Net profit", _rm(profit)), ("Status", "Unaudited management figures")]),
        ("Customers and concentration", [("Period", period), ("Top customer share", f"{customer_share}% of quarterly revenue"), ("Top customer", "Synthetic Customer A"), ("Revenue", _rm(revenue)), ("Review", "Confirm customer ledger and contracts")]),
        ("Suppliers and purchasing", [("Period", period), ("Largest supplier share", f"{supplier_share}% of purchases"), ("Largest supplier", "Synthetic Supplier B"), ("Cost of sales", _rm(cost)), ("Review", "Confirm supplier ledger and terms")]),
        ("Receivables ageing", [("Period", period), ("Trade receivables", _rm(receivables)), ("Over 90 days", _rm(0)), ("Top customer share", f"{customer_share}%"), ("Review", "Confirm ageing and collectability")]),
        ("Payables and obligations", [("Period", period), ("Trade payables", _rm(payables)), ("Disputed supplier balances", _rm(0)), ("Largest supplier share", f"{supplier_share}%"), ("Review", "Confirm supplier statements")]),
        ("Inventory and cash", [("Period", period), ("Inventory", _rm(inventory)), ("Cash and bank", _rm(cash)), ("Review", "Reconcile to stock and bank records")]),
        ("Working-capital position", [("Period", period), ("Receivables", _rm(receivables)), ("Inventory", _rm(inventory)), ("Payables", _rm(payables)), ("Net working capital", _rm(receivables + inventory - payables))]),
        ("Management risks and controls", [("Period", period), ("Customer concentration", f"{customer_share}% in largest customer"), ("Supplier dependence", f"{supplier_share}% in largest supplier"), ("Forecast status", "Management estimate, not audited"), ("Review", "Check concentration and mitigants")]),
    ]


def _facility_pages(facility_number: int) -> list[tuple[str, list[tuple[str, str]]]]:
    term_loan = facility_number == 1
    facility = "Term loan TL-001" if term_loan else "Overdraft OD-002"
    balance = 220000 if term_loan else 120000
    rate = Decimal("0.06") if term_loan else Decimal("0.08")
    security = "Machinery charge; valuation pending" if term_loan else "Director guarantee; legal review pending"
    schedule: list[tuple[str, str]] = []
    for month in range(1, 13):
        opening = balance - (month - 1) * 3000 if term_loan else balance
        interest = Decimal(opening) * rate / Decimal(12)
        principal = 3000 if term_loan else 0
        schedule.append((f"2026-{month:02d}", f"Principal {_rm(principal)}; interest {_rm(interest)}"))
    pages = [
        ("Facility terms", [("Facility", facility), ("Collateral or guarantee", security), ("Claimed equipment value", _rm(300000) if term_loan else "Not applicable"), ("Balance at 2025-12-31", _rm(balance)), ("Annual rate", f"{rate * 100:.1f}%"), ("Repayment type", "Monthly principal" if term_loan else "Revolving; principal callable"), ("Bank", "MAYBANK BERHAD"), ("Source status", "Synthetic bank statement; verify")]),
        ("Projected repayments: Jan-Jun", [("Facility", facility), *schedule[:6]]),
        ("Security and collateral", [("Facility", facility), ("Security reported", security), ("Claimed equipment value", _rm(300000) if term_loan else "Not applicable"), ("Asset ownership", "Company-reported; not verified" if term_loan else "No asset pledged in this facility"), ("Independent valuation", "Not supplied"), ("Legal enforceability", "Not verified")]),
        ("Covenants and conditions", [("Facility", facility), ("Financial covenant", "Debt-to-equity below 2.0x"), ("Reporting covenant", "Annual audited statements to bank"), ("Breach status", "Not independently confirmed"), ("Human check", "Obtain bank covenant confirmation")]),
        ("Year-end debt reconciliation", [("Facility", facility), ("2025-12-31 outstanding", _rm(balance)), ("Audited category", "Long-term borrowing" if term_loan else "Short-term borrowing"), ("Audited category amount", _rm(balance)), ("Reconciliation", "Amount matches audited category")]),
        ("Pricing and interest", [("Facility", facility), ("Annual interest rate", f"{rate * 100:.1f}%"), ("2026-01 estimate", _rm(Decimal(balance) * rate / 12)), ("2025 paid interest", "Not independently verified"), ("Human check", "Confirm actual bank charges")]),
        ("Projected repayments: Jul-Dec", [("Facility", facility), *schedule[6:]]),
        ("Verification boundaries", [("Facility", facility), ("2026 schedule", "Projected terms; confirm with bank"), ("2025 debt service", "Actual payments not verified"), ("Security value", "Independent valuation not supplied"), ("Legal status", "Human review required")]),
    ]
    return pages


def _forecast_pages() -> list[tuple[str, list[tuple[str, str]]]]:
    pages: list[tuple[str, list[tuple[str, str]]]] = []
    opening_cash = Decimal("200000")
    for month in range(1, 13):
        receipts = Decimal("150000")
        operating_payments = Decimal("125000")
        term_principal = Decimal("3000")
        term_interest = Decimal(220000 - (month - 1) * 3000) * Decimal("0.06") / 12
        overdraft_interest = Decimal("120000") * Decimal("0.08") / 12
        net_change = receipts - operating_payments - term_principal - term_interest - overdraft_interest
        closing_cash = opening_cash + net_change
        pages.append((
            f"2026-{month:02d} cash-flow forecast",
            [
                ("Forecast month", f"2026-{month:02d}"),
                ("Opening cash", _rm(opening_cash)),
                ("Projected customer receipts", _rm(receipts)),
                ("Projected operating payments", _rm(operating_payments)),
                ("Term-loan principal", _rm(term_principal)),
                ("Term-loan interest", _rm(term_interest)),
                ("Overdraft interest", _rm(overdraft_interest)),
                ("Projected net movement", _rm(net_change)),
                ("Projected closing cash", _rm(closing_cash)),
                ("Receipts assumption", "Flat FY2025 monthly revenue average"),
                ("Limitation", "Projection; not contracted or verified"),
            ],
        ))
        opening_cash = closing_cash
    return pages


def render_supporting_document(
    output_path: Path,
    profile: MultiYearCoherentFinancials,
    kind: PackageDocumentKind,
    index: int,
    page_count: int,
    title: str,
) -> None:
    if kind == PackageDocumentKind.MANAGEMENT_ACCOUNTS:
        sections = _management_pages(index)
        subtitle = f"FY2025 Q{index} | Unaudited management information"
    elif kind == PackageDocumentKind.FACILITY_STATEMENT:
        sections = _facility_pages(index)
        subtitle = f"Facility {index} | Balances at 2025-12-31"
    elif kind == PackageDocumentKind.CASH_FLOW_FORECAST:
        sections = _forecast_pages()
        subtitle = "2026 projection | Management assumptions"
    else:
        raise ValueError(f"Unsupported supporting kind: {kind}")
    if len(sections) != page_count:
        raise ValueError(f"Expected {page_count} sections for {kind}, got {len(sections)}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    pdf = canvas.Canvas(str(output_path), pagesize=A4)
    for page_number, (section, rows) in enumerate(sections, start=1):
        draw_page_frame(pdf, profile.company_name, title, page_number, page_count)
        y = draw_title(pdf, title.upper(), subtitle)
        y = draw_section(pdf, section, y)
        draw_key_values(pdf, rows, y, label_width=205, row_height=30)
        pdf.setFont("Helvetica-Oblique", 8)
        pdf.drawString(LEFT, 58, "Synthetic test data. Document-reported figures require independent verification.")
        pdf.showPage()
    pdf.save()
