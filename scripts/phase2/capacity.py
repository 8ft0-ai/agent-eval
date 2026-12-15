"""Phase 2 prospective capacity policy for the fixed NVIDIA routes.

Published API maxima, not claims of measured free-endpoint capacity:
https://build.nvidia.com/nvidia/nemotron-3.5-lightning-30b-a3b/apireference
https://build.nvidia.com/nvidia/nemotron-3-ultra-550b-a55b/apireference
https://build.nvidia.com/nvidia/nemotron-3.5-super-vl-120b-a12b/apireference
Build model specifications advertise 1M, 1M and 262K context respectively.
Super's 262K is the hosted catalogue configuration, not the architectural maximum.
Context declarations are not hosted-route qualification.
Historical scored and diagnostic paths do not use this policy.
"""
import json

CAPACITIES = {
    "nvidia/nemotron-3.5-lightning-30b-a3b": (1048576, 32768),
    "nvidia/nemotron-3-ultra-550b-a55b": (1048576, 32768),
    "nvidia/nemotron-3.5-super-vl-120b-a12b": (262144, 131072),
}
# Reuse the existing 420-second relay-response tolerance as an inactivity
# circuit breaker; the independent 900-second agent deadline still applies.
# This is a prospective policy, not a measured service-level guarantee.
PHASE2_IDLE_SECONDS = 420


def capacity_for(model):
    try:
        context, output = CAPACITIES[model]
    except (KeyError, TypeError) as exc:
        raise ValueError("unsupported Phase 2 capacity route") from exc
    return {"context_tokens": context, "output_tokens": output}


def transport_limits(model):
    """Bound memory, not normal inference: scale byte headroom with route capacity.

    Reserve 16 wire bytes per advertised token plus 1 MiB for JSON/tool
    envelopes; never shrink the historical response cap. This is conservative
    engineering headroom, not a tokenizer or a guarantee for arbitrary JSON.
    """
    capacity = capacity_for(model)
    return (1024 * 1024 + 16 * capacity["context_tokens"],
            max(2 * 1024 * 1024, 1024 * 1024 + 16 * capacity["output_tokens"]))


def capacity_request(body, model, *, require_stream=False):
    """Use the documented provider completion maximum for every Phase 2 harness.

    Replace lower CLI defaults under the common experimental policy.
    Preserve model identity, prompt, tools, sampling and streaming semantics.
    Reject malformed request bounds instead of hiding client protocol errors.
    Only Lightning documents -1 for disabling separate reasoning-budget
    enforcement; other routes retain native reasoning mode (high by default).
    """
    capacity = capacity_for(model)
    if not isinstance(body, dict) or body.get("model") != model:
        raise ValueError("Phase 2 model mismatch")
    bounds = [body[k] for k in ("max_tokens", "max_completion_tokens") if k in body]
    if (any(type(n) is not int or n <= 0 for n in bounds)
            or (require_stream and (body.get("stream") is not True or not bounds))):
        raise ValueError("invalid Phase 2 request bound")
    result = dict(body)
    result.pop("max_completion_tokens", None)
    # Native clients can reduce completion allowance to fit remaining context.
    # Without the exact served tokenizer, avoid expansion where context
    # pressure is plausible. Wire bytes plus template headroom are a conservative
    # screening proxy, not an exact token count or an input rejection threshold.
    input_proxy = len(json.dumps(body, ensure_ascii=True).encode("utf-8"))
    messages = body.get("messages")
    input_proxy += 1024 + (64 * len(messages) if isinstance(messages, list) else 0)
    if input_proxy + capacity["output_tokens"] >= capacity["context_tokens"]:
        if bounds:
            result["max_tokens"] = min(*bounds, capacity["output_tokens"])
        else:
            result.pop("max_tokens", None)
    else:
        result["max_tokens"] = capacity["output_tokens"]
    if model == "nvidia/nemotron-3.5-lightning-30b-a3b":
        result["reasoning_budget"] = -1
        if "chat_template_kwargs" in result:
            template = result["chat_template_kwargs"]
            if not isinstance(template, dict):
                raise ValueError("invalid chat template options")
            if "reasoning_budget" in template:
                result["chat_template_kwargs"] = {**template, "reasoning_budget": -1}
    return result
