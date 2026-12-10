"""No optional engines needed for launcher boundary tests."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from scripts.native_session import temporary_fixture,verify_junit,worker_env


class NativeSessionLauncherTests(unittest.TestCase):
    def test_existing_fixture_is_never_overwritten_or_removed(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)
            src,dest=p/"source.py",p/"dest.py"
            src.write_bytes(b"fixture")
            with temporary_fixture(src,dest):
                self.assertEqual(dest.read_bytes(),b"fixture")
            self.assertFalse(dest.exists())
            dest.write_bytes(b"fixture")
            with temporary_fixture(src,dest):
                pass
            self.assertTrue(dest.exists())
            dest.write_bytes(b"local edit")
            with self.assertRaises(RuntimeError):
                with temporary_fixture(src,dest):
                    pass
            self.assertEqual(dest.read_bytes(),b"local edit")

    def test_no_credentials_or_pytest_injection_in_child_environment(self):
        with patch.dict(os.environ,{"NOTION_TOKEN":"secret","DATABASE_URL":"secret",
                                    "PYTEST_ADDOPTS":"--override","PYTHONPATH":"other"}):
            env=worker_env("expected",{"EDWARD_NATIVE_SESSION":"synthetic"})
        self.assertNotIn("NOTION_TOKEN",env)
        self.assertNotIn("DATABASE_URL",env)
        self.assertNotIn("PYTEST_ADDOPTS",env)
        self.assertEqual(env["PYTHONPATH"],"expected")
        self.assertEqual(env["EDWARD_NATIVE_SESSION"],"synthetic")

    def test_junit_requires_four_named_passing_cases_not_skips(self):
        names=["test_two_native_turns_and_cumulative_restore",
            "test_native_narration_for_each_approved_turn[0]",
            "test_native_narration_for_each_approved_turn[1]",
            "test_native_narrator_retains_preceding_same_scene_without_future_leak"]
        cases=[f'<testcase name="{name}"/>' for name in names]
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"report.xml"
            path.write_text("<testsuite>"+"".join(cases)+"</testsuite>")
            verify_junit(path)
            for raw in (cases[:-1], cases[:-1]+[cases[0]],
                        cases[:-1]+[cases[-1].replace("/>","><skipped/></testcase>")],
                        cases[:-1]+[cases[-1].replace("/>","><failure/></testcase>")]):
                path.write_text("<testsuite>"+"".join(raw)+"</testsuite>")
                with self.assertRaises(ValueError):
                    verify_junit(path)
