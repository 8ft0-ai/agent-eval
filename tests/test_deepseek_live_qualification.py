import runpy
from pathlib import Path
import unittest
from unittest.mock import patch

q = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/deepseek/qualify_live.py"))


class LiveAdmission(unittest.TestCase):
    def test_authorisation(self):
        env = {"GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "workflow_dispatch",
               "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1",
               "DEEPSEEK_LIVE_AUTHORISED": "true"}
        with patch.dict("os.environ", env, clear=True):
            self.assertTrue(q["authorised"]())
        for key in env:
            with patch.dict("os.environ", {**env, key: "invalid"}, clear=True):
                self.assertFalse(q["authorised"]())

    def test_wire_bound(self):
        model = q["ROUTES"]["lightning"]
        good = {"model": model, "stream": True, "max_tokens": 4096}
        q["check_request"](good, model)
        for bad in ({**good, "model": "other"}, {**good, "stream": False},
                    {**good, "max_tokens": 4097}, {**good, "max_tokens": True},
                    {**good, "max_completion_tokens": 4097}, {**good, "route": "other"},
                    {"model": model, "stream": True}):
            with self.assertRaises(ValueError):
                q["check_request"](bad, model)

    def test_alias_is_super_only(self):
        self.assertIn(q["SUPER_ALIAS"], q["allowed_models"]("super"))
        self.assertNotIn(q["SUPER_ALIAS"], q["allowed_models"]("lightning"))
        self.assertNotIn(q["SUPER_ALIAS"], q["allowed_models"]("ultra"))
