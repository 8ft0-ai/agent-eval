"""Synthetic-only seam rehearsal for #104 drain and #105 grading controls.

No provider, repository credentials, GitHub, historical receipts or live launcher.
The verifier below accepts only the independently specified synthetic cases.
"""
from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys

from scripts.phase2 import integration
from scripts.phase2b import prospective_closeout as grading
from scripts.phase_next.cutoff import AdmissionRefused, ProspectiveCutoff, Usage

# The mock reviewer does not obtain its expected verdict from the cutoff adapter.
EXPECTED = {
    "complete": (grading.READY, "graded", 0),
    "partial_stream": ("accounting_unverified", "accounting_unverified", None),
    "hard_deadline": ("accounting_unverified", "accounting_unverified", None),
}


def _require(value, label):
    if not value:
        raise RuntimeError("qualification_failed:" + label)


def _wire_case(case):
    now = [0.0]
    sends = []
    worker = None
    local, peer = socket.socketpair()
    with local, peer:
        local.settimeout(3)
        peer.settimeout(3)

        def teardown(lease):
            _require(lease.sequence == 1 and worker is not None, "lease_identity")
            os.killpg(worker.pid, signal.SIGKILL)
            # Return the signal result promptly; confirm teardown outside the gate.
            return True

        gate = ProspectiveCutoff(run_seconds=10, grace_seconds=2, max_requests=2,
                                reserve_existing_budget=lambda: not sends.append(1),
                                interrupt_and_confirm=teardown, clock=lambda: now[0])
        lease = gate.admit()
        now[0] = 10
        try:
            gate.admit()
        except AdmissionRefused as exc:
            _require(str(exc) == "draining_or_closed" and len(sends) == 1, "soft_admission")
        else:
            raise RuntimeError("qualification_failed:soft_admission")
        try:
            if case == "hard_deadline":
                # A child in its own process group announces readiness, then
                # waits for bytes on the synthetic transport. Only that group is killed.
                # settimeout() sets O_NONBLOCK on the inherited FD.
                peer.setblocking(True)
                worker = subprocess.Popen(
                    [sys.executable, "-I", "-c",
                     "import os,sys; fd=int(sys.argv[1]); os.write(fd,b'R'); os.read(fd,1)",
                     str(peer.fileno())],
                    start_new_session=True, pass_fds=(peer.fileno(),),
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                peer.close()
                _require(local.recv(1) == b"R", "worker_readiness")
                now[0] = 12
            else:
                prefix = b"usage:2,3,5\n"
                peer.sendall(prefix + (b"done\n" if case == "complete" else b""))
                peer.shutdown(socket.SHUT_WR)
                with local.makefile("rb") as stream:
                    usage_line, terminal_line = stream.readline(48), stream.readline(16)
                _require(usage_line == prefix, "wire_usage")
                now[0] = 11
                _require(gate.complete(lease, usage=Usage(2, 3, 5),
                                       transport_complete=terminal_line == b"done\n"), "complete")
            result = gate.finish()
            if worker is not None:
                _require(worker.wait(timeout=3) == -signal.SIGKILL, "process_group_reaped")
                _require(local.recv(1) == b"", "transport_released")
                _require(not gate.complete(lease, usage=Usage(2, 3, 5),
                                           transport_complete=True), "late_usage_ignored")
        finally:
            if worker is not None and worker.poll() is None:
                os.killpg(worker.pid, signal.SIGKILL)
                worker.wait(timeout=3)
        _require(len(result.receipts) == 1 and len(sends) == 1, "one_physical_send")
        _require(result.cleanup_confirmed, "cleanup")
        return result


def qualify():
    """Exercise the adapter, then bind detached mock outcomes to sealed terminals."""
    expected, terminals, outcomes, receipts, independent = [], [], [], {}, {}
    verifier_fixture = {}
    controls = {}
    for i, case in enumerate(EXPECTED, 1):
        answer = _wire_case(case)
        aid = str(i) * 24
        identities = {"attempt_id": aid, "release_sha256": "e" * 64,
                      "runner_revision": "f" * 40, "evaluator_sha256": "a" * 64}
        expected.append(identities)
        label, disposition, score = EXPECTED[case]
        actual = grading.READY if answer.accounting_complete else "accounting_unverified"
        _require(actual == label, case)
        receipt = answer.receipts[0]
        labels = ("accounted", "transport_incomplete", "drain_deadline")
        _require(receipt.status == labels[i - 1], "receipt_class")
        _require(answer.drain_deadline_reached == (case == "hard_deadline"), "deadline_class")
        body = integration.canonical({"identity": identities, "attempted": True,
                                      "status": actual, "transport_disposition": receipt.status,
                                      "cleanup_confirmed": answer.cleanup_confirmed})
        receipts[aid] = body
        terminal = {**identities, "workflow_id": i, "workflow_attempt": 1,
                    "workflow_status": "completed", "terminal_status": actual,
                    "terminal_sha256": integration.digest(body)}
        terminals.append(terminal)
        detached = {"attempt_id": aid, "terminal_sha256": integration.digest(body),
                    "status": disposition, "score": score}
        review = integration.canonical(detached)
        independent[aid] = review
        verifier_fixture[aid] = detached
        outcomes.append({**terminal, "status": disposition, "score": score,
                         "evidence_sha256": integration.digest(review)})
        controls[case] = {"transport": receipt.status, "status": disposition, "score": score}

    def verify(row, review):
        fixture = verifier_fixture.get(row["attempt_id"])
        return fixture is not None and fixture == json.loads(review) == {k: row[k] for k in fixture}

    def reconcile(rows, evidence):
        return grading.check_closeout(expected, terminals, rows, terminal_receipts=receipts,
                                      independent_evidence=evidence, verify_independent=verify)

    pending = reconcile(outcomes[:-1], independent)
    _require(not pending["campaign_grading_resolved"] and
             pending["blocked"] == [(expected[-1]["attempt_id"], "pending_independent_review")],
             "terminal_is_not_grade")
    # A changed review whose checksum was recomputed is still not independent evidence.
    aid = expected[0]["attempt_id"]
    forged = integration.canonical({**verifier_fixture[aid], "score": 100})
    fabricated = [{**outcomes[0], "score": 100, "evidence_sha256": integration.digest(forged)},
                  *outcomes[1:]]
    rejected = reconcile(fabricated, {**independent, aid: forged})
    _require(rejected["blocked"] == [(aid, "unverified_independent_evidence")],
             "reject_forged_evidence")
    confirmed = reconcile(outcomes, independent)
    _require(confirmed["campaign_grading_resolved"] and
             [row[1:] for row in confirmed["resolved"]] ==
             [(value[1], value[2]) for value in EXPECTED.values()], "grade_reconciliation")
    return {"status": "offline_drain_and_closeout_qualified", "controls": controls,
            "pending_grade_blocked": True, "forged_evidence_blocked": True,
            "callback": grading.qualify_callback_controls()}


if __name__ == "__main__":
    print(json.dumps(qualify(), sort_keys=True))
