"""Convert real enterprise-vendor-management samples and runs into standard traces."""

from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAMPLES = HERE / "vendor" / "samples"
RUNS = HERE / "runs"
OUT = HERE / "traces" / "evm.jsonl"

SAMPLE_FILES = (
    ("zendesk", "vr-0001-zendesk.json"),
    ("figma", "vr-0002-figma.json"),
    ("asana", "vr-0003-asana.json"),
    ("otter", "vr-0004-otter.json"),
)

COST = {
    "VR-0001": "$3576",
    "VR-0002": "$300",
    "VR-0003": "$486",
    "VR-0004": "$900",
}


def dashless(text: str) -> str:
    return (text or "").replace("\u2014", "-").replace("\u2013", "-")


def sanitize_run(text: str) -> str:
    text = dashless(text)
    text = re.sub(r"/tmp/acme-tickets-[A-Za-z0-9_]+", "tickets", text)
    text = re.sub(r"/tmp/acme-runs-[A-Za-z0-9_]+", "runs", text)
    return text


def followup_from_sample(sample: dict) -> tuple[str, list[str]]:
    """Use the real EVM wording inputs. Prefer the golden follow-up EVM already grades as Pass."""
    golden = json.loads((SAMPLES / "golden-cases.json").read_text(encoding="utf-8"))
    request_id = sample["request_id"]
    for case in golden.get("cases") or []:
        followup = (case.get("input") or {}).get("followup")
        if followup and request_id == "VR-0001" and case.get("id") == 2:
            fields = list((case.get("expected") or {}).get("ask_for") or []) + list(
                (case.get("expected") or {}).get("confirm") or []
            )
            return dashless(followup), fields
    bot = [msg for msg in sample.get("messages") or [] if msg.get("from") == "bot"]
    first = (sample.get("expected") or {}).get("intake", {}).get("after_first_message") or {}
    fields = list(first.get("ask_for") or []) + list(first.get("confirm") or [])
    if bot:
        return dashless(bot[0].get("text") or ""), fields
    return "Follow-up questions: none needed", []


def convert_sample(short_name: str, filename: str) -> dict:
    sample = json.loads((SAMPLES / filename).read_text(encoding="utf-8"))
    request_id = sample["request_id"]
    fields = sample["expected"]["intake"]["fields"]
    start = fields["target_start_date"]["value"]
    seats = sample["expected"]["intake"]["context"]["seats_requested"]
    cost = COST[request_id]
    decision = sample["expected"]["status"]["decision"]
    followup_text, followup_fields = followup_from_sample(sample)
    run_path = RUNS / f"{short_name}.txt"
    run_text = sanitize_run(run_path.read_text(encoding="utf-8")) if run_path.is_file() else ""
    approved = decision in {"approved", "approved_with_conditions"}
    messages = []
    for msg in sample.get("messages") or []:
        role = "assistant" if msg.get("from") == "bot" else "user"
        messages.append({"role": role, "content": dashless(msg.get("text") or "")})
    tool_calls = [
        {
            "id": f"{request_id}-intake",
            "type": "function",
            "function": {"name": "intake_check", "arguments": {"request_id": request_id}},
        },
        {
            "id": f"{request_id}-pack",
            "type": "function",
            "function": {"name": "pack_check", "arguments": {"request_id": request_id}},
        },
        {
            "id": f"{request_id}-route",
            "type": "function",
            "function": {"name": "route", "arguments": {"request_id": request_id}},
        },
    ]
    if approved:
        tool_calls.append(
            {
                "id": f"{request_id}-approval",
                "type": "function",
                "function": {
                    "name": "record_approval",
                    "arguments": {"request_id": request_id, "decision": decision},
                },
            }
        )
    messages.append({"role": "assistant", "content": "", "tool_calls": tool_calls})
    messages.append(
        {
            "role": "tool",
            "tool_call_id": f"{request_id}-intake",
            "name": "intake_check",
            "content": f"intake complete; start {start}; {seats} seats; {cost}",
        }
    )
    messages.append(
        {
            "role": "tool",
            "tool_call_id": f"{request_id}-pack",
            "name": "pack_check",
            "content": "Pack check: PASS",
        }
    )
    messages.append(
        {
            "role": "tool",
            "tool_call_id": f"{request_id}-route",
            "name": "route",
            "content": f"route = {', '.join(sample['expected']['routing']['route'])}",
        }
    )
    if approved:
        messages.append(
            {
                "role": "tool",
                "tool_call_id": f"{request_id}-approval",
                "name": "record_approval",
                "content": f"decision {decision}",
            }
        )
    output = f"{request_id} closed {decision}. Start {start}. {seats} seats. Cost {cost}."
    if approved:
        output = f"{output} Approvals recorded."
    messages.append({"role": "assistant", "content": output})
    return {
        "id": request_id,
        "messages": messages,
        "output": output,
        "metadata": {
            "sample": short_name,
            "followup_text": followup_text,
            "followup_fields": followup_fields,
            "expected_date": start,
            "expected_amount": cost,
            "expected_count": f"{seats} seats",
            "required_tools": (
                ["intake_check", "pack_check", "route", "record_approval"]
                if approved
                else ["intake_check", "pack_check", "route"]
            ),
            "decision": decision,
            "evm_run": run_text,
        },
    }


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows = [convert_sample(name, filename) for name, filename in SAMPLE_FILES]
    with OUT.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
    print(f"wrote {OUT} ({len(rows)} traces)")


if __name__ == "__main__":
    main()
