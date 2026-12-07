"""Pinned native tool-output contract; no provider calls or harness install."""
import runpy
from pathlib import Path
import unittest

verify = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                           "scripts/deepseek/qualify_offline.py"))["verify_tool_result"]


class ToolResultTests(unittest.TestCase):
    def test_success(self):
        expected = "SCREEN_TEST_PASS " + "a" * 64
        for content in (expected, expected + "\n",
                        [{"type": "text", "text": expected + "\n"}]):
            verify(content, expected)

    def test_rejects_extra_output_and_malformed_content(self):
        expected = "SCREEN_TEST_PASS " + "a" * 64
        for content in (None, "", expected.replace("a", "b"),
                        expected + "\n[exit code: 1]",
                        expected + "\n[exit code: 0]",
                        expected + "\n[timed out after 1000ms]",
                        expected + "\n[killed by signal: SIGTERM]",
                        expected + "\n[stderr]\nerror",
                        expected + "\n[sandbox: file access denied]",
                        expected + "\n[still running after 1000ms]",
                        [{"type": "image", "text": expected}],
                        [{"type": "text", "text": expected},
                         {"type": "text", "text": "extra"}]):
            with self.subTest(content=content):
                with self.assertRaises(AssertionError):
                    verify(content, expected)


if __name__ == "__main__":
    unittest.main()
