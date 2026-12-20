"""The new case uses the same bounded controller and fake provider seam."""
import asyncio
import json
import unittest
from phase3 import recovery
from phase3.live import MODEL, drive


class Fake:
    def __init__(self, actions):
        self.actions = iter(actions)
        self.requests = []

    async def infer(self, request):
        self.requests.append(request)
        i = len(self.requests)
        return {"request_id": request["request_id"], "model": MODEL, "reported_model": MODEL,
                "finish_reason": "stop", "charge_evidence": "absent", "provider_response_id": f"fake-{i}",
                "usage": {"input_tokens": 10, "output_tokens": 10, "total_tokens": 20},
                "message": {"role": "assistant", "content": json.dumps(next(self.actions))}}


class RecoveryDriverTests(unittest.TestCase):
    def test_same_controller_uses_only_recovery_brief_and_observed_actions(self):
        data, _ = recovery.fixture()
        f = Fake(recovery.controls(data)["alternative_poll"][1])
        out = {"evidence": []}
        asyncio.run(drive(f, "synthetic-driver", out, case="recovery"))
        self.assertEqual(out["status"], "pass")
        self.assertEqual(out["grade"]["outcome"], "verified_recovery")
        self.assertEqual(out["grade"]["resumes_admitted"], 1)
        first = json.dumps(f.requests[0]["messages"])
        self.assertNotIn(data["proof"], first)
        self.assertNotIn(data["checkpoint"], first)
        self.assertNotIn(data["authority"], first)
        for request in f.requests:
            self.assertEqual(request["model"], MODEL)
            self.assertEqual(request["tools"], [])
            self.assertEqual(request["retries"], 0)
            self.assertFalse(request["paid_fallback"])
