"""Load and normalize local traces from chat JSONL, MCP logs, and Promptfoo output."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from grader_audit.models import ToolCall, Trace


FORMATS = ("chat", "mcp", "promptfoo", "normalized")


def load_traces(path: str | Path, fmt: str | None = None) -> list[Trace]:
    target = Path(path)
    if target.is_dir():
        traces: list[Trace] = []
        for child in sorted(target.iterdir()):
            if child.suffix.lower() in {".json", ".jsonl"}:
                traces.extend(load_traces(child, fmt))
        return traces
    text = target.read_text(encoding="utf-8")
    records = _parse_records(text, target.suffix.lower())
    detected = fmt or detect_format(records)
    if detected not in FORMATS:
        raise ValueError(f"unknown format {detected}")
    if detected == "normalized":
        return [_normalize_already(item, index) for index, item in enumerate(records)]
    if detected == "chat":
        return [_from_chat(item, index) for index, item in enumerate(records)]
    if detected == "mcp":
        return _from_mcp(records)
    return [_from_promptfoo(item, index) for index, item in enumerate(records)]


def detect_format(records: list[Any]) -> str:
    if not records:
        return "chat"
    sample = records[0]
    if isinstance(sample, dict):
        if sample.get("source_format") and "tool_calls" in sample and "messages" in sample:
            return "normalized"
        if _looks_promptfoo(sample) or any(_looks_promptfoo(item) for item in records if isinstance(item, dict)):
            return "promptfoo"
        if _looks_mcp(sample) or any(_looks_mcp(item) for item in records if isinstance(item, dict)):
            return "mcp"
        if "messages" in sample or "role" in sample:
            return "chat"
        if "results" in sample:
            return "promptfoo"
    return "chat"


def _parse_records(text: str, suffix: str) -> list[Any]:
    stripped = text.strip()
    if not stripped:
        return []
    if suffix == ".jsonl" or "\n" in stripped and not stripped.startswith("{") and not stripped.startswith("["):
        return [json.loads(line) for line in stripped.splitlines() if line.strip()]
    try:
        payload = json.loads(stripped)
    except json.JSONDecodeError:
        return [json.loads(line) for line in stripped.splitlines() if line.strip()]
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and isinstance(payload.get("results"), dict):
        inner = payload["results"].get("results")
        if isinstance(inner, list):
            return inner
    if isinstance(payload, dict) and isinstance(payload.get("results"), list):
        return payload["results"]
    if isinstance(payload, dict) and isinstance(payload.get("traces"), list):
        return payload["traces"]
    return [payload]


def _looks_promptfoo(item: dict[str, Any]) -> bool:
    return any(key in item for key in ("prompt", "response", "vars", "success", "gradingResult")) and (
        "provider" in item or "prompt" in item or "gradingResult" in item or "vars" in item
    )


def _looks_mcp(item: dict[str, Any]) -> bool:
    if item.get("jsonrpc") == "2.0":
        return True
    if item.get("method") == "tools/call":
        return True
    if "params" in item and isinstance(item.get("params"), dict) and "name" in item["params"]:
        return True
    return False


def _normalize_already(item: dict[str, Any], index: int) -> Trace:
    trace = Trace.from_dict(item)
    if not trace.id:
        trace.id = f"trace-{index + 1}"
    if not trace.output:
        trace.output = _last_assistant(trace.messages)
    return trace


def _from_chat(item: dict[str, Any], index: int) -> Trace:
    if "messages" in item:
        messages = [_normalize_message(msg) for msg in item.get("messages") or []]
        trace_id = str(item.get("id") or item.get("trace_id") or f"chat-{index + 1}")
        metadata = dict(item.get("metadata") or {})
        for key in ("fields", "expected", "followup_fields"):
            if key in item and key not in metadata:
                metadata[key] = item[key]
    else:
        messages = [_normalize_message(item)]
        trace_id = str(item.get("id") or f"chat-{index + 1}")
        metadata = {}
    tool_calls = _tool_calls_from_messages(messages)
    output = str(item.get("output") or _last_assistant(messages))
    return Trace(
        id=trace_id,
        source_format="chat",
        messages=messages,
        tool_calls=tool_calls,
        output=output,
        metadata=metadata,
        raw=item,
    )


def _normalize_message(message: dict[str, Any]) -> dict[str, Any]:
    role = message.get("role") or message.get("from") or "assistant"
    if role == "bot":
        role = "assistant"
    if role == "requester":
        role = "user"
    content = message.get("content", message.get("text", ""))
    normalized = {"role": role, "content": _content_to_text(content)}
    if message.get("tool_calls"):
        normalized["tool_calls"] = message["tool_calls"]
    if message.get("tool_call_id"):
        normalized["tool_call_id"] = message["tool_call_id"]
    if message.get("name"):
        normalized["name"] = message["name"]
    blocks = content if isinstance(content, list) else message.get("content")
    if isinstance(blocks, list):
        tool_calls = []
        tool_results = []
        texts = []
        for block in blocks:
            if not isinstance(block, dict):
                texts.append(str(block))
                continue
            kind = block.get("type")
            if kind in {"text", "output_text"}:
                texts.append(str(block.get("text") or ""))
            elif kind in {"tool_use", "tool_call"}:
                tool_calls.append(
                    {
                        "id": block.get("id") or "",
                        "type": "function",
                        "function": {
                            "name": block.get("name") or "",
                            "arguments": block.get("input") or block.get("arguments") or {},
                        },
                    }
                )
            elif kind in {"tool_result"}:
                tool_results.append(block)
        if texts:
            normalized["content"] = "\n".join(texts)
        if tool_calls:
            normalized["tool_calls"] = tool_calls
        if tool_results:
            normalized["tool_results"] = tool_results
    return normalized


def _content_to_text(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict):
                parts.append(str(item.get("text") or item.get("content") or ""))
            else:
                parts.append(str(item))
        return "\n".join(part for part in parts if part)
    return str(content)


def _tool_calls_from_messages(messages: list[dict[str, Any]]) -> list[ToolCall]:
    pending: dict[str, ToolCall] = {}
    ordered: list[ToolCall] = []
    for message in messages:
        for raw in message.get("tool_calls") or []:
            function = raw.get("function") if isinstance(raw.get("function"), dict) else raw
            call = ToolCall(
                name=str(function.get("name") or raw.get("name") or ""),
                arguments=_as_dict(function.get("arguments") or raw.get("arguments") or raw.get("input")),
                call_id=str(raw.get("id") or ""),
            )
            ordered.append(call)
            if call.call_id:
                pending[call.call_id] = call
        if message.get("role") == "tool" or message.get("tool_call_id"):
            call_id = str(message.get("tool_call_id") or "")
            target = pending.get(call_id)
            if target is None and ordered:
                target = ordered[-1]
            if target is not None:
                payload = message.get("content")
                if _looks_error(payload):
                    target.error = str(payload)
                else:
                    target.result = payload
        for block in message.get("tool_results") or []:
            call_id = str(block.get("tool_use_id") or block.get("id") or "")
            target = pending.get(call_id)
            if target is None:
                continue
            payload = block.get("content")
            if block.get("is_error") or _looks_error(payload):
                target.error = _content_to_text(payload)
            else:
                target.result = payload
    return ordered


def _from_mcp(records: list[Any]) -> list[Trace]:
    traces: list[Trace] = []
    pending: dict[str, dict[str, Any]] = {}
    loose: list[dict[str, Any]] = []
    for index, item in enumerate(records):
        if not isinstance(item, dict):
            continue
        if item.get("method") == "tools/call" or (
            isinstance(item.get("params"), dict) and item.get("params", {}).get("name") and "result" not in item
        ):
            call_id = str(item.get("id") if item.get("id") is not None else f"mcp-{index + 1}")
            pending[call_id] = item
            continue
        if "result" in item or "error" in item:
            call_id = str(item.get("id") if item.get("id") is not None else "")
            request = pending.pop(call_id, None)
            traces.append(_mcp_pair(request, item, call_id or f"mcp-{index + 1}"))
            continue
        if item.get("name") and ("arguments" in item or "params" in item):
            loose.append(item)
    for call_id, request in pending.items():
        traces.append(_mcp_pair(request, None, call_id))
    for index, item in enumerate(loose):
        traces.append(_mcp_pair(item, {"result": item.get("result"), "error": item.get("error")}, str(item.get("id") or f"mcp-loose-{index + 1}")))
    if not traces and records:
        traces.append(
            Trace(
                id="mcp-1",
                source_format="mcp",
                messages=[],
                tool_calls=[],
                output=json.dumps(records[0], sort_keys=True),
                raw=records,
            )
        )
    return traces


def _mcp_pair(request: dict[str, Any] | None, response: dict[str, Any] | None, call_id: str) -> Trace:
    params = {}
    if request:
        params = request.get("params") if isinstance(request.get("params"), dict) else request
    name = str((params or {}).get("name") or (request or {}).get("name") or "unknown_tool")
    arguments = _as_dict((params or {}).get("arguments") or (request or {}).get("arguments"))
    error = None
    result = None
    if response:
        if response.get("error"):
            error = _stringify_error(response.get("error"))
        else:
            result = response.get("result", response.get("content"))
    call = ToolCall(name=name, arguments=arguments, result=result, error=error, call_id=call_id)
    output = error or _content_to_text(result) or json.dumps(result, sort_keys=True) if result is not None else ""
    messages = [
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": call_id,
                    "type": "function",
                    "function": {"name": name, "arguments": arguments},
                }
            ],
        },
        {"role": "tool", "tool_call_id": call_id, "name": name, "content": output},
    ]
    return Trace(
        id=f"mcp-{call_id}",
        source_format="mcp",
        messages=messages,
        tool_calls=[call],
        output=output if isinstance(output, str) else str(output),
        metadata={"mcp_id": call_id},
        raw={"request": request, "response": response},
    )


def _from_promptfoo(item: dict[str, Any], index: int) -> Trace:
    response = item.get("response")
    if isinstance(response, dict):
        output = str(response.get("output") or response.get("text") or "")
    else:
        output = str(response or item.get("output") or "")
    prompt = item.get("prompt")
    if isinstance(prompt, dict):
        prompt_text = str(prompt.get("raw") or prompt.get("text") or json.dumps(prompt, sort_keys=True))
    else:
        prompt_text = str(prompt or "")
    vars_ = item.get("vars") if isinstance(item.get("vars"), dict) else {}
    messages = [
        {"role": "user", "content": prompt_text},
        {"role": "assistant", "content": output},
    ]
    tool_calls = []
    raw_tools = item.get("toolCalls") or item.get("tool_calls") or (response.get("toolCalls") if isinstance(response, dict) else None)
    if isinstance(raw_tools, list):
        for raw in raw_tools:
            if isinstance(raw, dict):
                tool_calls.append(
                    ToolCall(
                        name=str(raw.get("name") or raw.get("function", {}).get("name") or ""),
                        arguments=_as_dict(raw.get("arguments") or raw.get("function", {}).get("arguments")),
                        result=raw.get("result") or raw.get("output"),
                        error=raw.get("error"),
                    )
                )
    trace_id = str(item.get("id") or item.get("trace_id") or vars_.get("id") or f"promptfoo-{index + 1}")
    metadata = {
        "success": item.get("success"),
        "vars": vars_,
        "score": item.get("score"),
        "gradingResult": item.get("gradingResult"),
    }
    return Trace(
        id=trace_id,
        source_format="promptfoo",
        messages=messages,
        tool_calls=tool_calls,
        output=output,
        metadata=metadata,
        raw=item,
    )


def _last_assistant(messages: list[dict[str, Any]]) -> str:
    for message in reversed(messages):
        if message.get("role") == "assistant" and message.get("content"):
            return str(message.get("content"))
    if messages:
        return str(messages[-1].get("content") or "")
    return ""


def _as_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            return {"value": value}
    return {}


def _looks_error(payload: Any) -> bool:
    text = _content_to_text(payload).lower()
    return any(token in text for token in ("error", "exception", "traceback", "failed", "timeout"))


def _stringify_error(error: Any) -> str:
    if isinstance(error, dict):
        return str(error.get("message") or json.dumps(error, sort_keys=True))
    return str(error)
