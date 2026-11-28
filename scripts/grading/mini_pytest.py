"""A tiny dependency-free pytest-json-report-compatible runner for smoke tasks.

This is not a pytest replacement. It exists so the bundled smoke task and
control gates can run in minimal local environments where pytest and
pytest-json-report are not installed.
"""

from __future__ import annotations

import argparse
import importlib.util
import inspect
import json
import sys
import time
import traceback
from pathlib import Path
from types import ModuleType
from typing import Any


def _load_module(path: Path, index: int) -> ModuleType:
    module_name = f"_opencode_eval_smoke_test_{index}_{path.stem}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load test module: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def _discover(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        if path.is_file() and path.name.startswith("test_") and path.suffix == ".py":
            files.append(path)
        elif path.is_dir():
            files.extend(sorted(path.rglob("test_*.py")))
    return sorted(dict.fromkeys(files))


def _crash(exc: BaseException) -> dict[str, Any]:
    return {
        "path": f"{type(exc).__module__}.{type(exc).__name__}",
        "message": str(exc),
        "traceback": traceback.format_exc(),
    }


def run(paths: list[str], *, report_file: str) -> int:
    start = time.monotonic()
    root = Path.cwd()
    src = root / "src"
    for candidate in (str(src), str(root)):
        if candidate not in sys.path:
            sys.path.insert(0, candidate)

    test_files = _discover([Path(p) for p in paths])
    tests: list[dict[str, Any]] = []
    collectors: list[dict[str, Any]] = []

    for index, path in enumerate(test_files):
        try:
            module = _load_module(path, index)
        except BaseException as exc:  # collection failure
            collectors.append({
                "nodeid": str(path),
                "outcome": "error",
                "result": None,
                "call": {"outcome": "error", "crash": _crash(exc)},
            })
            continue

        for name, value in sorted(vars(module).items()):
            if not name.startswith("test_") or not callable(value):
                continue
            nodeid = f"{path}::{name}"
            test: dict[str, Any] = {"nodeid": nodeid, "name": name}
            try:
                sig = inspect.signature(value)
                if sig.parameters:
                    raise TypeError("mini_pytest does not support test function parameters/fixtures")
                value()
            except AssertionError as exc:
                test.update({"outcome": "failed", "call": {"outcome": "failed", "crash": _crash(exc)}})
            except BaseException as exc:
                test.update({"outcome": "error", "call": {"outcome": "error", "crash": _crash(exc)}})
            else:
                test.update({"outcome": "passed", "call": {"outcome": "passed"}})
            tests.append(test)

    passed = sum(1 for t in tests if t.get("outcome") == "passed")
    failed = sum(1 for t in tests if t.get("outcome") == "failed")
    errors = sum(1 for t in tests if t.get("outcome") == "error") + len(collectors)
    total = len(tests) + len(collectors)
    report = {
        "created": time.time(),
        "duration": round(time.monotonic() - start, 6),
        "exitcode": 0 if failed == 0 and errors == 0 else 1,
        "summary": {
            "total": total,
            "collected": total,
            "passed": passed,
            "failed": failed,
            "error": errors,
            "errors": errors,
            "skipped": 0,
        },
        "collectors": collectors,
        "tests": tests,
    }
    output = Path(report_file)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    if total == 0:
        print("mini_pytest: no tests discovered", file=sys.stderr)
        return 5
    if failed or errors:
        print(f"mini_pytest: {passed}/{total} passed, failed={failed}, errors={errors}")
        return 1
    print(f"mini_pytest: {passed}/{total} passed")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mini_pytest")
    parser.add_argument("paths", nargs="*")
    parser.add_argument("-q", action="store_true", help="accepted for compatibility")
    parser.add_argument("--json-report", action="store_true", help="accepted for compatibility")
    parser.add_argument("--json-report-file", default=".opencode_eval/report.json")
    args = parser.parse_args(argv)
    return run(args.paths or ["tests"], report_file=args.json_report_file)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
