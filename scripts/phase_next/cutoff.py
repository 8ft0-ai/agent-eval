"""Opt-in admission/drain contract for a new, independently qualified release.

This module is not a launcher and imports no provider or frozen runner code.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import threading
import time
from typing import Callable


MAX_GRACE_SECONDS = 120


class AdmissionRefused(RuntimeError):
    """A physical provider attempt was not admitted."""


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int
    total_tokens: int

    def valid(self) -> bool:
        return (all(type(n) is int and n >= 0 for n in
                    (self.input_tokens, self.output_tokens, self.total_tokens))
                and self.total_tokens == self.input_tokens + self.output_tokens)


@dataclass(frozen=True, eq=False)
class Admission:
    sequence: int


@dataclass(frozen=True)
class Receipt:
    sequence: int
    status: str
    usage: Usage | None = None


@dataclass(frozen=True)
class Closeout:
    receipts: tuple[Receipt, ...]
    drain_deadline_reached: bool
    cleanup_confirmed: bool

    @property
    def accounting_complete(self) -> bool:
        return (bool(self.receipts) and self.cleanup_confirmed
                and all(r.usage is not None for r in self.receipts))


class ProspectiveCutoff:
    """Gate each physical request, including retries, and seal content-free receipts.

    A serial relay owns one active request; concurrent or automatic restarting
    requests cannot consume grace. A separate supervisor must call finish() even
    if its client or transport is blocked. Integration supplies an existing
    budget reservation and a nonblocking interruption that cannot depend on the
    stuck request's thread. No short deadline is added to historical releases.
    """

    def __init__(
        self,
        *,
        run_seconds: float,
        grace_seconds: float,
        max_requests: int,
        reserve_existing_budget: Callable[[], bool],
        interrupt_and_confirm: Callable[[Admission], bool],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if (type(run_seconds) not in (float, int)
                or not 0 < run_seconds <= threading.TIMEOUT_MAX - MAX_GRACE_SECONDS
                or type(grace_seconds) not in (float, int)
                or not 0 < grace_seconds <= MAX_GRACE_SECONDS
                or type(max_requests) is not int or max_requests <= 0):
            raise ValueError("invalid prospective cutoff envelope")
        self._clock = clock
        self.soft_deadline = clock() + run_seconds
        self.hard_deadline = self.soft_deadline + grace_seconds
        if not math.isfinite(self.hard_deadline):
            raise ValueError("invalid prospective cutoff deadline")
        self._limit = max_requests
        self._reserve = reserve_existing_budget
        self._interrupt = interrupt_and_confirm
        self._cv = threading.Condition()
        self._active: Admission | None = None
        self._receipts: list[Receipt] = []
        self._closing = False
        self._sealed: Closeout | None = None

    def admit(self) -> Admission:
        """Reserve and issue one lease immediately before the physical request."""
        with self._cv:
            if self._closing or self._clock() >= self.soft_deadline:
                raise AdmissionRefused("draining_or_closed")
            if self._active is not None:
                raise AdmissionRefused("request_already_in_flight")
            if len(self._receipts) >= self._limit or self._reserve() is not True:
                raise AdmissionRefused("request_or_existing_budget_exhausted")
            if self._clock() >= self.soft_deadline:
                # A reserve crossing the deadline is conservatively consumed.
                raise AdmissionRefused("draining_or_closed")
            admission = Admission(len(self._receipts) + 1)
            self._active = admission
            return admission

    def complete(
        self, admission: Admission, *, usage: Usage | None,
        transport_complete: bool,
    ) -> bool:
        """Accept one terminal receipt before hard cutoff; late evidence is ignored."""
        with self._cv:
            if self._active is not admission or self._clock() >= self.hard_deadline:
                return False
            if transport_complete is not True:
                receipt = Receipt(admission.sequence, "transport_incomplete")
            elif type(usage) is not Usage or not usage.valid():
                receipt = Receipt(admission.sequence, "usage_incomplete")
            else:
                receipt = Receipt(admission.sequence, "accounted", usage)
            self._receipts.append(receipt)
            self._active = None
            self._cv.notify_all()
            return True

    def finish(self) -> Closeout:
        """Close admission, drain only to the hard deadline and seal the receipt."""
        with self._cv:
            if self._sealed is not None:
                return self._sealed
            if self._closing:
                raise RuntimeError("only one supervisor may close the run")
            self._closing = True
            self._cv.notify_all()
            while self._active is not None:
                remaining = self.hard_deadline - self._clock()
                if remaining <= 0:
                    break
                self._cv.wait(timeout=remaining)
            expired = self._active
            if expired is not None:
                self._receipts.append(Receipt(expired.sequence, "drain_deadline"))
                self._active = None
        # A concrete release adapter must make this action nonblocking, and must
        # verify terminal cleanup separately before authorising carry-forward.
        cleanup_confirmed = True
        if expired is not None:
            try:
                cleanup_confirmed = self._interrupt(expired) is True
            except Exception:
                cleanup_confirmed = False
        with self._cv:
            self._sealed = Closeout(tuple(self._receipts), expired is not None,
                                    cleanup_confirmed)
            return self._sealed
