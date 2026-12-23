"""Deterministic SHA-256 run hash."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def canonical_dumps(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def run_hash(payload: Any) -> str:
    digest = hashlib.sha256(canonical_dumps(payload).encode("utf-8")).hexdigest()
    return digest
