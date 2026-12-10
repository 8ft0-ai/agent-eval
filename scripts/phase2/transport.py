"""Bounded owner-side JSON transport for the isolated Phase 2 evaluator.

The external driver, not the candidate, supplies scoring decisions. Transport
bounds are not proof that a candidate-originated observation is trustworthy.
"""
import json
import os
import select
import time

MAX_MESSAGE = 1_000_000


def write_json_line(stream, value, deadline):
    raw = (json.dumps(value, allow_nan=False) + "\n").encode()
    if len(raw) > MAX_MESSAGE:
        raise ValueError("request exceeds transport cap")
    fd = stream.fileno()
    blocking = os.get_blocking(fd)
    os.set_blocking(fd, False)
    try:
        while raw:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not select.select([], [fd], [], remaining)[1]:
                raise TimeoutError("worker write deadline")
            try:
                n = os.write(fd, raw)
            except BlockingIOError:
                continue
            if n <= 0:
                raise RuntimeError("worker write incomplete")
            raw = raw[n:]
    finally:
        os.set_blocking(fd, blocking)


class BoundedObservations:
    """Mixin for the existing owner-local isolated evaluator adapter.

    One absolute deadline includes callback writes and reads. An outer cell
    deadline is checked before each operation; container lifecycle cleanup is
    still owned by the existing Docker adapter's finally path.
    """
    observation_seconds = 4
    cell_deadline = None
    observation_deadline = None

    def deadline(self, seconds):
        local = time.monotonic() + seconds
        if self.cell_deadline is not None:
            local = min(local, self.cell_deadline)
        if self.observation_deadline is not None:
            local = min(local, self.observation_deadline)
        if local <= time.monotonic():
            raise TimeoutError("evaluator deadline")
        return local

    def begin(self, *args):
        self.deadline(15)
        return super().begin(*args)

    def observe(self, *args):
        self.observation_deadline = self.deadline(self.observation_seconds)
        try:
            return super().observe(*args)
        finally:
            self.observation_deadline = None

    def send(self, value):
        return write_json_line(self.worker.stdin, value, self.deadline(self.observation_seconds))

    def receive(self, deadline):
        return super().receive(min(deadline, self.deadline(15)))


def run_capped(args, raw, deadline, limit=1_500_000):
    """Run a trusted local helper with bounded input, output and elapsed time.

    Used for independent filesystem observations, not to execute candidate
    source on the controller. The owning adapter removes its container.
    """
    import subprocess
    if type(raw) is not bytes or len(raw) > MAX_MESSAGE:
        raise ValueError("helper input exceeds cap")
    proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL)
    out = bytearray()
    try:
        infd, outfd = proc.stdin.fileno(), proc.stdout.fileno()
        os.set_blocking(infd, False)
        os.set_blocking(outfd, False)
        while True:
            if not raw and not proc.stdin.closed:
                proc.stdin.close()
            left = deadline-time.monotonic()
            if left <= 0:
                raise TimeoutError("helper deadline")
            reads, writes, _ = select.select([outfd], [] if proc.stdin.closed else [infd], [], left)
            if not reads and not writes:
                raise TimeoutError("helper deadline")
            if infd in writes:
                try:
                    n = os.write(infd, raw)
                except BlockingIOError:
                    n = 0
                raw = raw[n:]
            if outfd in reads:
                try:
                    data = os.read(outfd, min(65536, limit+1-len(out)))
                except BlockingIOError:
                    continue
                if not data:
                    break
                out.extend(data)
                if len(out)>limit:
                    raise ValueError("helper output exceeds cap")
        if raw:
            raise RuntimeError("helper ended before reading request")
        if proc.wait(timeout=max(0, deadline-time.monotonic())) != 0:
            raise RuntimeError("helper failed")
        return bytes(out)
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError("helper deadline") from exc
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=3)
        proc.stdin.close()
        proc.stdout.close()
