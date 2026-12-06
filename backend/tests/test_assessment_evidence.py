import json
from pathlib import Path

import pytest

from app.agent import nodes
from app.explainability.summary import RiskSummary, remove_unsupported_bank_totals
from app.ingestion.synthetic import GeneratorConfig, generate
from tests.test_agent_full_graph import FakeLLM, FakeVectorStore, UnavailableLLM


def _validated_state(tmp_path: Path) -> dict:
    pdf, _ = generate(GeneratorConfig(seed=42, n_transactions=6), tmp_path)
    state = {"application_id": "evidence-test", "pdf_paths": [str(pdf), str(pdf)]}
    state.update(nodes.parse_node(state))
    state.update(nodes.extract_node(state, store=FakeVectorStore()))
    state.update(nodes.validate_node(state))
    state.update(nodes.ratios_node(state))
    return state


def test_package_bank_total_requires_all_statement_citations() -> None:
    cash_flow = {
        "net_cash_change": "324000.00",
        "monthly_credits": {"2025-01": "150000", "2025-02": "150000"},
        "monthly_debits": {"2025-01": "123000", "2025-02": "123000"},
    }
    bank_ids = {"jan:summary:0", "feb:summary:0"}
    text = (
        "Net cash increase was RM324,000 for the year [jan:summary:0].\n\n"
        "The current ratio was 2.06 [fin:period:0]."
    )

    corrected, changed = remove_unsupported_bank_totals(text, cash_flow, bank_ids)
    assert changed
    assert "324,000" not in corrected
    assert "current ratio" in corrected

    supported = "Net cash increase was RM324,000 [jan:summary:0][feb:summary:0]."
    assert remove_unsupported_bank_totals(supported, cash_flow, bank_ids) == (supported, False)
    monthly = "January net cash increase was RM27,000 [jan:summary:0]."
    assert remove_unsupported_bank_totals(monthly, cash_flow, bank_ids) == (monthly, False)
    total_credits = "Total credits were RM300,000 [jan:summary:0]."
    assert remove_unsupported_bank_totals(total_credits, cash_flow, bank_ids)[1]


def test_summary_removes_bank_total_with_one_monthly_source(tmp_path: Path) -> None:
    state = _validated_state(tmp_path)
    bank_ids = [
        f"{metric['document_id']}:summary:0"
        for metric in state["ratios"]["bank_statement_metrics"]
    ]
    assert len(set(bank_ids)) == 2
    amount = float(state["ratios"]["package_cash_flow"]["net_cash_change"])

    class UnsupportedBankTotal(FakeLLM):
        def generate_structured(self, prompt, schema):
            answer = super().generate_structured(prompt, schema)
            if schema is RiskSummary:
                answer.body = (
                    f"Package net cash change was RM{amount:,.2f} [{bank_ids[0]}]. "
                    "Verify monthly sources."
                )
            return answer

    state.update(nodes.assess_5c_node(state, llm=FakeLLM(), store=FakeVectorStore()))
    result = nodes.summarise_node(state, llm=UnsupportedBankTotal())
    summary = json.loads(result["risk_summary"])

    assert f"{amount:,.2f}" not in summary["body"]
    assert "Verify monthly sources" in summary["body"]
    assert any("package-wide bank total" in error.message for error in result["errors"])


def test_final_nodes_consume_canonical_results_without_recomputation(tmp_path, monkeypatch):
    state = _validated_state(tmp_path)
    state["ratios"]["bank_statement_metrics"][0]["net_change"] = "12345.67"
    state["ratios"]["package_cash_flow"]["net_cash_change"] = "76543.21"

    def unexpected_recomputation(*args, **kwargs):
        raise AssertionError("Final nodes must consume the validated state")

    for name in (
        "run_checks",
        "run_cross_doc_checks",
        "compute_metrics",
        "compute_financial_ratios",
    ):
        monkeypatch.setattr(nodes, name, unexpected_recomputation)
    provider = FakeLLM()
    state.update(nodes.assess_5c_node(state, llm=provider, store=FakeVectorStore()))
    state.update(nodes.summarise_node(state, llm=provider))
    for prompt, _ in provider.calls:
        assert "DUPLICATE_DOCUMENT" in prompt
        assert "MISSING_BANK_MONTHS" in prompt
        assert "12345.67" in prompt
        assert "76543.21" in prompt
        assert state["statements"][0].bank_name in prompt
    summary = json.loads(state["risk_summary"])
    assert "DUPLICATE_DOCUMENT" in summary["body"]
    assert "MISSING_BANK_MONTHS" in summary["body"]
    assert any(
        "DUPLICATE_DOCUMENT" in flag
        for flag in state["five_c"]["character"]["flags_for_human_review"]
    )


def test_fallback_preserves_uncited_inventory_findings_and_deduplicated_totals(tmp_path):
    state = _validated_state(tmp_path)
    expected_net = state["ratios"]["package_cash_flow"]["net_cash_change"]
    state.update(nodes.assess_5c_node(state, llm=UnavailableLLM(), store=FakeVectorStore()))
    state.update(nodes.summarise_node(state, llm=UnavailableLLM()))
    summary = json.loads(state["risk_summary"])
    assert "DUPLICATE_DOCUMENT" in summary["body"]
    assert "MISSING_BANK_MONTHS" in summary["body"]
    assert "(package inventory check)" in summary["body"]
    assert f"{float(expected_net):,.2f}" in summary["body"]
    assert "No deterministic cross-document inconsistency" not in summary["body"]


def test_assessment_requires_prior_node_outputs():
    with pytest.raises(ValueError, match="validation and ratios"):
        nodes.assess_5c_node({}, llm=FakeLLM())


def test_citation_retry_failure_keeps_analysis_recoverable(tmp_path):
    state = _validated_state(tmp_path)

    class InvalidFiveC(FakeLLM):
        def generate_structured(self, prompt, schema):
            if self.calls:
                raise RuntimeError("Provider limit")
            answer = super().generate_structured(prompt, schema)
            answer.character.evidence_chunk_ids = ["unknown:page:0"]
            return answer

    assessment = nodes.assess_5c_node(state, llm=InvalidFiveC(), store=FakeVectorStore())
    assert assessment["five_c"]["character"]["evidence_chunk_ids"] == []
    assert any("Citation correction unavailable" in error.message for error in assessment["errors"])

    state.update(nodes.assess_5c_node(state, llm=FakeLLM(), store=FakeVectorStore()))

    class InvalidSummary(FakeLLM):
        def generate_structured(self, prompt, schema):
            if self.calls:
                raise RuntimeError("Provider limit")
            answer = super().generate_structured(prompt, schema)
            if schema is RiskSummary:
                answer.body += " Unsupported claim [unknown:page:0]."
            return answer

    summary = nodes.summarise_node(state, llm=InvalidSummary())
    assert "unknown:page:0" not in summary["risk_summary"]
    assert any("Citation correction unavailable" in error.message for error in summary["errors"])
