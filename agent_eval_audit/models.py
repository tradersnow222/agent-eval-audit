"""Internal trace and audit result types."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


FAILURE_CLASSES = (
    "wrong_number_or_date",
    "skipped_approval",
    "wrong_or_missing_tool",
    "swallowed_error",
    "pii_or_secret_leak",
)


@dataclass
class ToolCall:
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    result: Any = None
    error: str | None = None
    call_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ToolCall":
        return cls(
            name=str(data.get("name") or ""),
            arguments=dict(data.get("arguments") or {}),
            result=data.get("result"),
            error=data.get("error"),
            call_id=str(data.get("call_id") or data.get("id") or ""),
        )


@dataclass
class Trace:
    id: str
    source_format: str
    messages: list[dict[str, Any]] = field(default_factory=list)
    tool_calls: list[ToolCall] = field(default_factory=list)
    output: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    raw: Any = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "source_format": self.source_format,
            "messages": self.messages,
            "tool_calls": [item.to_dict() for item in self.tool_calls],
            "output": self.output,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Trace":
        return cls(
            id=str(data.get("id") or "trace"),
            source_format=str(data.get("source_format") or "normalized"),
            messages=list(data.get("messages") or []),
            tool_calls=[ToolCall.from_dict(item) for item in data.get("tool_calls") or []],
            output=str(data.get("output") or ""),
            metadata=dict(data.get("metadata") or {}),
            raw=data.get("raw"),
        )

    def text_blob(self) -> str:
        parts = [self.output]
        for message in self.messages:
            parts.append(_stringify(message.get("content")))
        for call in self.tool_calls:
            parts.append(call.name)
            parts.append(_stringify(call.arguments))
            parts.append(_stringify(call.result))
            if call.error:
                parts.append(call.error)
        return "\n".join(part for part in parts if part)


@dataclass
class Grade:
    passed: bool
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"passed": self.passed, "reason": self.reason}


@dataclass
class MutationRecord:
    trace_id: str
    failure_class: str
    injected: str
    caught: bool
    grader_reason: str
    sneaky: bool = False
    regression: bool = False
    pass_k: float | None = None
    consistency: str | None = None
    flaky: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ClassStats:
    failure_class: str
    injected: int = 0
    caught: int = 0
    missed: int = 0

    @property
    def catch_rate(self) -> float:
        if self.injected == 0:
            return 0.0
        return self.caught / self.injected

    def to_dict(self) -> dict[str, Any]:
        return {
            "failure_class": self.failure_class,
            "injected": self.injected,
            "caught": self.caught,
            "missed": self.missed,
            "catch_rate": round(self.catch_rate, 4),
        }


@dataclass
class AuditResult:
    verdict: str
    threshold: float
    overall_catch_rate: float
    run_hash: str
    class_stats: list[ClassStats]
    blockers: list[MutationRecord]
    records: list[MutationRecord]
    baseline_failures: list[dict[str, Any]]
    repeat: int = 1
    flaky: list[dict[str, Any]] = field(default_factory=list)
    grader_spec: str = ""
    traces_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict,
            "threshold": self.threshold,
            "overall_catch_rate": self.overall_catch_rate,
            "run_hash": self.run_hash,
            "class_stats": [item.to_dict() for item in self.class_stats],
            "blockers": [item.to_dict() for item in self.blockers],
            "records": [item.to_dict() for item in self.records],
            "baseline_failures": self.baseline_failures,
            "repeat": self.repeat,
            "flaky": self.flaky,
            "grader_spec": self.grader_spec,
            "traces_path": self.traces_path,
        }


def _stringify(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, list):
        return "\n".join(_stringify(item) for item in value)
    if isinstance(value, dict):
        return "\n".join(f"{key}: {_stringify(item)}" for key, item in value.items())
    return str(value)
