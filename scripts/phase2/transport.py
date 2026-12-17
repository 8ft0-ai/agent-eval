"""Bounded owner-side JSON transport for the isolated Phase 2 evaluator.

The external driver, not the candidate, supplies scoring decisions. Transport
bounds are not proof that a candidate-originated observation is trustworthy.
"""
from contextlib import ExitStack
import json
import os
import select
import subprocess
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


class CleanupUnconfirmed(RuntimeError):
    """The evaluator could not confirm termination of its isolated worker."""

    def __init__(self, *, evaluation_timed_out):
        super().__init__("evaluator cleanup unconfirmed")
        self.evaluation_timed_out = evaluation_timed_out


def cleanup_worker(container, worker, scratch, *, evaluation_timed_out=False):
    """Always attempt client teardown, even if the Docker daemon fails."""
    confirmed = False
    try:
        try:
            result = subprocess.run(
                ["docker", "rm", "-f", container], capture_output=True, timeout=10
            )
            if result.returncode == 0:
                confirmed = True
            else:
                result = subprocess.run(
                    ["docker", "ps", "-a", "--filter", f"name=^{container}$",
                     "--format", "{{.Names}}"], capture_output=True, timeout=5, check=True
                )
                confirmed = not result.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    finally:
        try:
            if worker is not None:
                try:
                    worker.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    worker.kill()
                    worker.wait(timeout=3)
        except (OSError, subprocess.SubprocessError):
            confirmed = False
        finally:
            try:
                with ExitStack() as cleanup:
                    cleanup.callback(scratch.cleanup)
                    if worker is not None:
                        cleanup.callback(worker.stdin.close)
                        cleanup.callback(worker.stdout.close)
            except OSError:
                confirmed = False
    if not confirmed:
        raise CleanupUnconfirmed(evaluation_timed_out=evaluation_timed_out)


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


def run_agent_capped(args, env, budget_event, timeout, *, provider_hold_event=None,
                     output_cap=4*1024*1024, diagnostic_stats=None):
    """Drain agent diagnostics continuously; bound retained bytes, not execution."""
    if type(output_cap) is not int or output_cap < 0:
        raise ValueError("invalid diagnostic retention cap")
    import signal
    import subprocess
    proc=subprocess.Popen(args,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT,start_new_session=True)
    out=bytearray();deadline=time.monotonic()+timeout;reason=None
    seen=0; eof=False
    try:
        fd=proc.stdout.fileno();os.set_blocking(fd,False)
        while True:
            left=deadline-time.monotonic()
            if provider_hold_event is not None and provider_hold_event.is_set():reason='provider_transient_exhausted';break
            if budget_event.is_set():reason='request_budget_exhausted';break
            if left<=0:reason='agent_timeout';break
            if eof:
                if proc.poll() is not None:
                    return proc.returncode, bytes(out), None
                time.sleep(min(left, 0.25))
                continue
            if not select.select([fd],[],[],min(left,0.25))[0]:continue
            try:data=os.read(fd,65536)
            except BlockingIOError:continue
            if not data:
                eof=True
                continue
            seen += len(data)
            out.extend(data[:max(0, output_cap-len(out))])
        return {'provider_transient_exhausted':126,'request_budget_exhausted':125,
                'agent_timeout':124}[reason],bytes(out),reason
    finally:
        if reason is not None or proc.poll() is None:
            try:os.killpg(proc.pid,signal.SIGTERM)
            except ProcessLookupError:pass
            try:proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                try:os.killpg(proc.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                proc.wait(timeout=3)
            # A leader can exit before its descendants; still close the group.
            try:os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError:pass
        proc.stdout.close()
        if diagnostic_stats is not None:
            diagnostic_stats.update(bytes_seen=seen, bytes_retained=len(out),
                                    truncated=seen>len(out))
