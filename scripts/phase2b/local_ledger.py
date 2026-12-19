"""Nexus serial first-pass ledger: reuse Phase 2 locking and durable writes.

No provider calls. The approved executor is injected by the separate owner-local
launcher. A missing terminal receipt after dispatch is an ambiguous effect, not
a licence to repeat a scored cell. A contained terminal failure can continue.
"""
import json
from pathlib import Path

from scripts.phase2 import artifacts, integration


def identity(release_sha256, cell):
    if len(release_sha256) != 64 or any(c not in "0123456789abcdef" for c in release_sha256):
        raise ValueError("invalid release digest")
    body = {"release_sha256": release_sha256, "cell": cell}
    return {**body, "attempt_id": integration.digest(integration.canonical(body))[:24]}


def read(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
        raise ValueError("unsafe ledger receipt")
    raw = path.read_bytes()
    obj = json.loads(raw)
    if integration.canonical(obj) != raw:
        raise ValueError("noncanonical ledger receipt")
    return obj


def run_serial(root, release_sha256, cells, eligible, execute, *, resume=None):
    """Resume only unstarted eligible cells; never repeat ambiguous effects.

    The launcher verifies the frozen release/admission beforehand. The executor
    must persist candidate artefacts and report their digests before returning.
    No implicit retry on exceptions or interrupted execution.
    """
    if len({c["ordinal"] for c in cells}) != len(cells):
        raise ValueError("duplicate ordinal")
    with artifacts.lock(root) as ledger:
        # A ledger belongs to exactly one frozen prospective release. A new
        # release cannot silently start the same cells under different IDs.
        integration.persist(ledger / "campaign.json", integration.canonical({
            "release_sha256": release_sha256, "cells": cells,
            "eligible": sorted([list(arm) for arm in eligible]),
        }))
        results = []
        for cell in cells:
            ident = identity(release_sha256, cell)
            attempt = ledger / ident["attempt_id"]
            intent = attempt / "intent.json"
            terminal = attempt / "terminal.json"
            if terminal.exists():
                result = read(terminal)
                if result.get("identity") != ident:
                    raise ValueError("terminal binding mismatch")
                if result.get("attempted") is True:
                    if read(intent) != ident:
                        raise ValueError("intent binding mismatch")
                elif intent.exists():
                    raise ValueError("unexpected missing-cell intent")
                # Reconcile the exact evidence before accepting a terminal record.
                files = result.get("artefacts", {})
                if type(files) is not dict:
                    raise ValueError("invalid artefact inventory")
                for name, digest in files.items():
                    if name not in ("run.json", "telemetry.jsonl", "result.patch"):
                        raise ValueError("unexpected artefact")
                    f = attempt / name
                    if f.is_symlink() or not f.is_file() or integration.digest(f.read_bytes()) != digest:
                        raise ValueError("terminal artefact changed")
                results.append(result)
                if result.get("hold") is True:
                    break
                continue
            if intent.exists():
                if read(intent) != ident:
                    raise ValueError("intent binding mismatch")
                if resume is None:
                    raise RuntimeError("HOLD: ambiguous first-pass dispatch; reconcile without rerun")
                result = resume(ident, attempt)
                if result.get("attempted") is not True or result.get("identity") != ident or type(result.get("hold")) is not bool:
                    raise ValueError("invalid resumed disposition")
            elif (cell["agent"], cell["model"]) not in eligible:
                result = {"identity": ident, "status": "configuration_unavailable",
                          "attempted": False, "artefacts": {}, "hold": False}
            else:
                integration.persist(intent, integration.canonical(ident))
                result = execute(ident, attempt)
                if (type(result) is not dict or result.get("identity") != ident
                        or result.get("attempted") is not True
                        or type(result.get("hold")) is not bool):
                    raise ValueError("invalid executor disposition")
            for name, digest in result.get("artefacts", {}).items():
                if name not in ("run.json", "telemetry.jsonl", "result.patch"):
                    raise ValueError("unexpected artefact")
                f = attempt / name
                if f.is_symlink() or not f.is_file() or integration.digest(f.read_bytes()) != digest:
                    raise ValueError("executor artefact binding mismatch")
            integration.persist(terminal, integration.canonical(result))
            results.append(result)
            if result.get("hold") is True:
                break
        return results
