"""Offline hosted transport qualification: never contact NVIDIA in tests."""
import asyncio
import io
import json
import os
import unittest
from urllib.error import HTTPError
from unittest.mock import patch

from phase3 import hosted
from phase3.live import MODEL, Stop


class Response(io.BytesIO):
    pass


class Opener:
    def __init__(self, data=None, status=None):
        self.data, self.status = data, status
        self.calls = []

    def open(self, request, timeout):
        self.calls.append((request, timeout))
        if self.status:
            raise HTTPError(request.full_url, self.status, "not echoed", {}, None)
        return Response(json.dumps(self.data).encode())


class HostedTests(unittest.TestCase):
    def request(self):
        return {"request_id":"t1","model":MODEL,"messages":[{"role":"user","content":"synthetic"}],
                "tools":[],"stream":False,"paid_fallback":False,"retries":0,"max_output_tokens":100}

    def reply(self):
        return {"id":"r1","model":MODEL,"choices":[{"finish_reason":"stop","message":{
            "role":"assistant","content":'{"kind":"wait"}'}}],
            "usage":{"prompt_tokens":9,"completion_tokens":2,"total_tokens":11}}

    def test_only_one_pinned_post_and_only_model_facing_fields(self):
        fake = Opener(self.reply())
        out = asyncio.run(hosted.Nvidia("fake", opener=fake).infer(self.request()))
        req, _ = fake.calls[0]
        self.assertEqual(len(fake.calls), 1)
        self.assertEqual((req.full_url,req.get_method()), (hosted.ENDPOINT,"POST"))
        self.assertEqual(set(json.loads(req.data)), {"model","messages","stream","max_tokens","temperature","chat_template_kwargs"})
        self.assertEqual(out["request_id"], "t1")
        self.assertEqual(out["usage"]["total_tokens"], 11)
        self.assertEqual(out["charge_evidence"], "absent")

    def test_limits_reject_before_outbound(self):
        for k,v in [("retries",1),("paid_fallback",True),("model","other"),("tools",[{}]),("max_output_tokens",1537)]:
            fake=Opener(self.reply())
            with self.assertRaises(Stop):
                asyncio.run(hosted.Nvidia("fake",opener=fake).infer(self.request()|{k:v}))
            self.assertEqual(fake.calls, [])

    def test_quota_and_redirect_fail_without_retry(self):
        for code in (302,429):
            fake=Opener(status=code)
            with self.assertRaises(Stop):
                asyncio.run(hosted.Nvidia("fake",opener=fake).infer(self.request()))
            self.assertEqual(len(fake.calls),1)
        self.assertIsNone(hosted.NoRedirect().redirect_request(None,None,302,None,None,"https://example.org"))

    def test_charge_and_provider_tools_reject(self):
        response=self.reply()
        response["usage"]["cost"]=0.01
        with self.assertRaisesRegex(Stop,"unsafe_charge_evidence"):
            asyncio.run(hosted.Nvidia("fake",opener=Opener(response)).infer(self.request()))
        response=self.reply()
        response["choices"][0]["message"]["tool_calls"]=[{}]
        with self.assertRaisesRegex(Stop,"provider_payload_invalid"):
            asyncio.run(hosted.Nvidia("fake",opener=Opener(response)).infer(self.request()))

    def test_non_github_or_unapproved_launch_is_no_op(self):
        with patch.dict(os.environ,{},clear=True):
            self.assertEqual(hosted.main(),2)
        with patch.dict(os.environ,{"GITHUB_ACTIONS":"true","GITHUB_REPOSITORY":"unapproved/fork",
                    "NVIDIA_API_KEY":"track-me"},clear=True):
            self.assertEqual(hosted.main(),2)
            self.assertEqual(os.environ["NVIDIA_API_KEY"],"track-me")
