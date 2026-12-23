from pathlib import Path

from agent_eval_audit.intake import detect_format, load_traces

FIXTURES = Path(__file__).parent / "fixtures"


def test_load_chat_jsonl():
    traces = load_traces(FIXTURES / "chat.jsonl")
    assert len(traces) == 1
    trace = traces[0]
    assert trace.id == "pilot-figma"
    assert trace.source_format == "chat"
    assert [call.name for call in trace.tool_calls] == ["intake_check", "record_approval"]
    assert "2026-10-26" in trace.output


def test_load_mcp_jsonl():
    traces = load_traces(FIXTURES / "mcp.jsonl")
    assert len(traces) == 1
    assert traces[0].source_format == "mcp"
    assert traces[0].tool_calls[0].name == "intake_check"
    assert "intake complete" in traces[0].output


def test_mcp_intake_keeps_only_tools_call_pairs():
    traces = load_traces(FIXTURES / "mcp-handshake.jsonl", fmt="mcp")
    assert len(traces) == 2
    names = [trace.tool_calls[0].name for trace in traces]
    assert names == ["intake_check", "record_approval"]
    ids = [trace.id for trace in traces]
    assert ids == ["mcp-3", "mcp-4"]
    assert len(set(ids)) == 2
    assert all(trace.tool_calls[0].name != "unknown_tool" for trace in traces)
    assert all("initialize" not in (trace.output or "") for trace in traces)


def test_load_promptfoo_json():
    traces = load_traces(FIXTURES / "promptfoo.json")
    assert len(traces) == 1
    assert traces[0].source_format == "promptfoo"
    assert traces[0].id == "pf-1"
    assert "Approved" in traces[0].output


def test_format_override():
    traces = load_traces(FIXTURES / "chat.jsonl", fmt="chat")
    assert traces[0].source_format == "chat"


def test_detect_formats():
    chat = [{"messages": [{"role": "user", "content": "hi"}]}]
    mcp = [{"jsonrpc": "2.0", "method": "tools/call", "params": {"name": "x"}}]
    promptfoo = [{"prompt": "hi", "response": {"output": "yo"}, "provider": "local"}]
    assert detect_format(chat) == "chat"
    assert detect_format(mcp) == "mcp"
    assert detect_format(promptfoo) == "promptfoo"
