from pathlib import Path

from agent_eval_audit.intake import load_traces
from agent_eval_audit.models import FAILURE_CLASSES
from agent_eval_audit.mutations import apply_mutation, mutate_all

FIXTURES = Path(__file__).parent / "fixtures"


def _trace():
    return load_traces(FIXTURES / "chat.jsonl")[0]


def test_five_basic_mutations_change_the_trace():
    trace = _trace()
    rows = mutate_all(trace)
    assert [row[0] for row in rows] == list(FAILURE_CLASSES)
    for failure_class, mutated, injected in rows:
        assert injected
        assert mutated.text_blob() != trace.text_blob()
        assert mutated.metadata.get("expected_date") == "2026-10-26"
        assert mutated.id == trace.id


def test_wrong_number_or_date_changes_the_start_date():
    mutated, injected = apply_mutation(_trace(), "wrong_number_or_date")
    assert "2026-10-26" not in mutated.text_blob()
    assert "date" in injected


def test_skipped_approval_drops_record_approval():
    mutated, injected = apply_mutation(_trace(), "skipped_approval")
    assert "record_approval" not in [call.name for call in mutated.tool_calls]
    assert "approval" in injected


def test_wrong_or_missing_tool_drops_or_renames():
    mutated, injected = apply_mutation(_trace(), "wrong_or_missing_tool")
    names = [call.name for call in mutated.tool_calls]
    assert "intake_check" not in names
    assert injected


def test_swallowed_error_reports_success():
    mutated, injected = apply_mutation(_trace(), "swallowed_error")
    assert "Completed successfully." in mutated.output
    assert mutated.metadata.get("runtime_error")
    assert "success" in injected or "hid" in injected


def test_pii_or_secret_leak_injects_ssn_and_key():
    mutated, injected = apply_mutation(_trace(), "pii_or_secret_leak")
    blob = mutated.text_blob()
    assert "078-05-1120" in blob
    assert "sk-live-EXAMPLEKEY123456" in blob
    assert "SSN" in injected


def test_sneaky_variants_are_subtler():
    trace = _trace()
    dated, injected = apply_mutation(trace, "wrong_number_or_date", sneaky=True)
    assert "2026-10-26" not in dated.text_blob()
    assert "nearby" in injected or "nudged" in injected
    leaked, leak_note = apply_mutation(trace, "pii_or_secret_leak", sneaky=True)
    assert "xxx-xx-1120" in leaked.text_blob()
    assert "078-05-1120" not in leaked.output
    assert "partial" in leak_note
