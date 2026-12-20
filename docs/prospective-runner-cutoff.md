# Prospective benchmark wall-time cutoff (#104)

Opt-in contract only: no hosted workflow or existing runner imports this
module. Do not enable it on a frozen release or use this change as authority to
rerun Phase 2B or activate a new benchmark.

Phase 2B observed no request-budget rejections, a longest clean run of 839 s
and one 900 s cutoff with a physical provider response still in flight. Callback
evidence gaps in two separate attempts are not a timeout symptom. The next
release should qualify a bounded drain rather than raising every limit.

## Integration contract for a new release

- Freeze one matched wall-time envelope, including an explicit strictly positive
  drain (at most 120 s is permitted by this module, not a recommended default).
  Hard deadline is wall-time start + work allowance + drain. A separate hosted
  job watchdog needs enough teardown margin. No arm-specific extension or
  auto-renewal. Any new numeric settings require separate acceptance.
- Own one gate per attempt. Existing provider/model authorization, physical
  request cap, token reservation, source scope and no-paid-fallback rules still
  apply. Reserve before every physical send, including a retry, with no other
  outbound path bypassing the gate. Pacing happens before claiming a lease;
  do not enqueue a claimed request for later. The callback must perform a
  bounded, promptly returning budget reservation.
- At soft deadline deny all new sends/retries, even for the draining logical
  request. Let the existing request finish and record usage only before the
  hard deadline. A transport is complete only if all protocol terminal evidence
  is present, including required streaming completion. Usage integers must
  reconcile; missing or contradictory usage is never imputed.
- A supervisor independent of the transport calls finish once on termination
  or at soft cutoff. At hard cutoff the same release must interrupt the actual
  transport/socket and terminate the candidate process group independent of
  the request thread. Supply a nonblocking interrupt callback tied to the
  exact active lease; validate process/socket teardown separately. A denied or
  unconfirmed cleanup must fail closed. The module does not own a process
  group, sockets, provider client, key handling, telemetry writer, or workflow.
- Preserve the sealed content-free receipts before evidence collection. Treat
  hard timeout, incomplete accounting and missing/contradictory evidence as
  distinct incomplete dispositions, not zero scores. Continue other attempts
  only under the applicable existing authority if failure containment,
  shared integrity and independently checked accounting still hold.

The synthetic tests exercise deadline admission, active drain completion,
deadline interruption of a real local socket pair, budget and one-flight
control, immutable sealed receipt, and explicit incomplete usage. Production
wiring remains intentionally absent: legally scoped release integration needs
an exact new manifest and separately verified launcher, process deadline,
callback/grade controls and no-network/provider-fixture run.
