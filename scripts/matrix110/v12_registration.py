"""Read-only preflight for the separate v12 MiniMax cohort, not dispatch authority."""
from hashlib import sha256
import json

from scripts.matrix110 import standalone as m
from scripts.matrix110 import v11_continuation as old
from scripts.matrix110 import v11_registration as reg

BASELINE = "1bf3668ced3c3ade41ef9ffeb8f2dc10a2032cd7"
TAG = "standalone-public-v12"
RUNNER = "92a6ca69fb5bed578ee291894c3a722a49a63c13"
MINIMAX_TIMEOUT_MS = 90000
CONFIGURATION = "full-440-v12-minimax-remaining-20261207"
ATTEMPTED = 365
PREFIX = 213
PENDING = 75
HELD = "62cd6be132ba34a068488976"
PREVIOUS = "69bb94fa8beeb1d7e49bbf7d"
KEYS_SHA256 = "9fd5b9a10b700d69edfa95e44eb6ffea9c97311f42be1e84944f0affacf699e1"


def hold(reason):
    raise RuntimeError("HOLD: v12 registration " + reason)


def preflight():
    """Preserve the stopped v11 cohort, including both ungraded failures.

    Require the actual v11 fail-closed disposition, not a reset of its breaker.
    This preflight precedes all v12 scored activity; later continuation will
    require a separately reviewed qualification-backed registration.
    """
    paths = ("results/attempts", "results/patches", "results/telemetry", "reports")
    if old.git(m, "diff", "--name-status", BASELINE, "HEAD", "--", *paths):
        hold("accepted evidence changed")
    if old.git(m, "status", "--porcelain", "--untracked-files=all", "--", *paths):
        hold("uncommitted evidence")
    pending = reg.frozen_queue()
    if (reg.ATTEMPTED + PREFIX != ATTEMPTED or len(pending) != PREFIX + PENDING
            or pending[PREFIX-2][0] != PREVIOUS or pending[PREFIX-1][0] != HELD):
        hold("unexpected frozen transition boundary")
    expected_hold = "HOLD: v11 operational quarantine second operational failure in frozen chunk: " + HELD
    try:
        old.plan(m, max_cells=64)
    except RuntimeError as error:
        if str(error) != expected_hold:
            raise
    else:
        hold("v11 breaker no longer latched")
    for index, (ident, _) in enumerate(pending):
        receipt = m.ROOT / "results/attempts" / (ident + ".json")
        if index < PREFIX:
            if not receipt.is_file() or receipt.is_symlink():
                hold("missing attempted receipt")
        else:
            for folder, suffix in (("attempts", ".json"), ("patches", ".patch"),
                                   ("telemetry", ".jsonl")):
                path = m.ROOT / "results" / folder / (ident + suffix)
                if path.exists() or path.is_symlink():
                    hold("untouched cell already has evidence")
    keys = [m.combination_key(config) for _, config in pending[PREFIX:]]
    raw = (json.dumps(keys, separators=(",", ":")) + "\n").encode()
    if (len(keys) != PENDING or len(set(keys)) != PENDING
            or any(key[0] != "minimax" for key in keys)
            or sha256(raw).hexdigest() != KEYS_SHA256):
        hold("remaining combination census changed")
    return keys


if __name__ == "__main__":
    keys = preflight()
    print("PASS: 365 prior dispositions preserved; 75 untouched MiniMax combinations")
    print("V12_CONFIGURATION", CONFIGURATION)
    print("KEYS_SHA256", KEYS_SHA256)
    print("NEXT", *keys[0])
    print("V11_CIRCUIT_BREAKER", "HOLD")
