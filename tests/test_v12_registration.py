"""Offline checks of the v11-to-v12 transition; no dispatch or inference."""
from types import SimpleNamespace
from unittest import TestCase, mock

from scripts.matrix110 import v11_registration as v11
from scripts.matrix110 import v12_registration as v12


class V12TransitionTests(TestCase):
    def test_only_untouched_suffix_and_original_latched_breaker(self):
        with mock.patch.object(v11.subprocess, "run", return_value=SimpleNamespace(returncode=0)):
            pending = v11.frozen_queue()
        expected = "HOLD: v11 operational quarantine second operational failure in frozen chunk: " + v12.HELD
        with (mock.patch.object(v12.old, "git", return_value=""),
              mock.patch.object(v11, "frozen_queue", return_value=pending),
              mock.patch.object(v12.old, "plan", side_effect=RuntimeError(expected))):
            keys = v12.preflight()
        self.assertEqual(len(keys), 75)
        self.assertEqual(keys[0], ("minimax", "mini", "refactor.backwards_compatible_api_001", 1))
        self.assertEqual(len(set(keys)), 75)
        self.assertTrue(all(k[0] == "minimax" for k in keys))
        for error in (None, RuntimeError("unexpected hold")):
            with (mock.patch.object(v12.old, "git", return_value=""),
                  mock.patch.object(v11, "frozen_queue", return_value=pending),
                  mock.patch.object(v12.old, "plan", side_effect=error),
                  self.assertRaises(RuntimeError)):
                v12.preflight()
        with (mock.patch.object(v12.old, "git", return_value="M\tresults/attempts/old.json"),
              mock.patch.object(v12.old, "plan") as plan,
              self.assertRaisesRegex(RuntimeError, "accepted evidence changed")):
            v12.preflight()
            plan.assert_not_called()
