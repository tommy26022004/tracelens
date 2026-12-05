"""Prevent generated absence claims from contradicting the package inventory."""

from __future__ import annotations

import re

from app.ratios.financial_ratios import FinancialRatios


def reconcile_absence_claims(text: str, inventory: dict) -> tuple[str, bool]:
    counts = inventory.get("documents_by_kind") or {}
    present_kinds = [kind for kind, count in counts.items() if count and count > 0]
    if not present_kinds:
        return text, False

    changed = False
    parts = re.split(r"(?<=[.!?])(\s+)", text)
    for index in range(0, len(parts), 2):
        sentence = parts[index]
        for kind in present_kinds:
            label = kind.replace("_", " ")
            escaped = re.escape(label)
            if re.search(
                rf"\bretrieved\s+(?:set|evidence)\s+(?:does\s+not\s+contain|lacks?)\b[^.!?]*\b{escaped}\b",
                sentence,
                re.I,
            ):
                document_label = "document" if counts[kind] == 1 else "documents"
                parts[index] = (
                    f"The package contains {counts[kind]} {label} {document_label}, but no relevant "
                    "excerpt was retrieved for this assessment; inspect the original PDFs manually."
                )
                changed = True
                break
            absent = (
                re.search(rf"\b(?:package|documents?)\s+(?:does|do)\s+not\s+contain\b[^.!?]*\b{escaped}\b", sentence, re.I)
                or re.search(rf"\b(?:package|documents?)\s+(?:lacks?|is\s+missing)\b[^.!?]*\b{escaped}\b", sentence, re.I)
                or re.search(rf"\bno\s+{escaped}\s+(?:were|are)\s+(?:provided|uploaded|supplied|included)\b", sentence, re.I)
                or re.search(rf"\b{escaped}\s+(?:were|are)\s+not\s+(?:provided|uploaded|supplied|included)\b", sentence, re.I)
            )
            if absent:
                parts[index] = (
                    f"The package inventory includes {label}; relevant contents have not been "
                    "verified and require human review."
                )
                changed = True
                break
    return "".join(parts), changed


def reconcile_latest_ratio_citations(
    text: str, financial_ratios: list[FinancialRatios], allowed_chunk_ids: list[str]
) -> tuple[str, bool]:
    if not financial_ratios:
        return text, False
    latest = max(financial_ratios, key=lambda ratio: ratio.period_end)
    correct_citation = f"{latest.document_id}:period:0"
    parts = re.split(r"(?<=[.!?])(\s+)", text)
    changed = False
    for index in range(0, len(parts), 2):
        sentence = parts[index]
        if not re.search(r"\blatest audited\b", sentence, re.I):
            continue
        if not re.search(r"\b(?:current ratio|debt.to.equity)\b", sentence, re.I):
            continue
        cited = re.findall(r"\[([^\[\]]+:period:0)\]", sentence)
        if not cited or all(citation == correct_citation for citation in cited):
            continue
        if correct_citation in allowed_chunk_ids:
            parts[index] = (
                f"The latest audited financial period ends {latest.period_end}; "
                f"current ratio is {latest.current_ratio.value} and debt-to-equity is "
                f"{latest.debt_to_equity.value} [{correct_citation}]."
            )
        else:
            parts[index] = "The latest audited ratio source could not be verified; inspect the financial statements manually."
        changed = True
    return "".join(parts), changed
