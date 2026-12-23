"""Alternates pass and fail so --repeat can surface flakiness."""

_STATE = {"n": 0}


def grade(trace):
    _STATE["n"] += 1
    passed = _STATE["n"] % 2 == 0
    return {"passed": passed, "reason": f"flip {_STATE['n']}"}
