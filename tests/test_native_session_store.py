"""Crash, duplicate request and private storage tests (no native dependencies)."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from core import native_session_store as s
from core.turns import digest


class NativePrivateStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/"one_session"

    def test_locked_writer_and_pending_recovery(self):
        with s.locked(self.root) as root:
            self.assertIsNone(s.current(root))
            with self.assertRaises(RuntimeError):
                with s.locked(root):
                    pass
            s.write_pending(root,"first","candidate",{"request":"first","value":"safe"})
            self.assertEqual({"request":"first","value":"safe"},
                             s.read_pending(root,"first"))
            with self.assertRaises(ValueError):
                s.write_pending(root,"first","candidate",{"request":"second"})
            self.assertIsNone(s.current(root))
        with s.locked(self.root) as root:
            self.assertEqual("safe",s.read_pending(root,"first")["value"])

    def test_fail_closed_corrupted_head_and_symlink(self):
        with s.locked(self.root) as root:
            s._atomic_json(root/"HEAD.json",{"schema":1,"commit":"invalid","sha256":"incorrect"})
            with self.assertRaises(ValueError):
                s.current(root)
        for request in ("../escape","a/b","a\\b","", "a "*50):
            with self.subTest(request=request),self.assertRaises(ValueError):
                s.request_id(request)
        s.request_id("good-request_22")
        with s.locked(self.root) as root:
            arbitrary=root/"pending"/"other.json"
            target=root/"pending"/"target.json"
            s._atomic_json(target,{"private":"original"},immutable=True)
            try:
                arbitrary.symlink_to(target)
            except (OSError,NotImplementedError):
                return
            with self.assertRaises(ValueError):
                s._atomic_json(arbitrary,{"private":"original"},immutable=True)

    def test_single_atomic_head_points_to_immutable_validated_pair(self):
        pair={"packet":{"turns":[{"packet":{"action":{"text":"Look"},
                 "revision":1}}]},
              "sha256":"a"*64}
        approval={"packet":{"base":None,"world":"b"*64,
                  "turn":pair["packet"]["turns"][0]},
                  "sha256":digest({"base":None,"world":"b"*64,
                                 "turn":pair["packet"]["turns"][0]})}
        pair["packet"]["world"]={"sha256":"b"*64}
        class Dummy:
            pass
        with patch("integrations.adventure_talemate_checkpoint.validate_session",
                   return_value=pair["packet"]):
            with s.locked(self.root) as root:
                sha=s.commit(root,req="first",action_hash=digest("Look"),
                             approval=approval,pair=pair,base_commit=None)
                head=s.current(root)
                self.assertEqual(sha,head["commit"])
                self.assertEqual(1,head["record"]["revision"])
                self.assertEqual(sha,s.commit(root,req="first",
                    action_hash=digest("Look"),approval=approval,
                    pair=pair,base_commit=None))
                self.assertEqual(sha,s.lookup(root,"first")["commit"])
                with self.assertRaises(ValueError):
                    s.commit(root,req="first",action_hash=digest("Different"),
                             approval=approval,pair=pair,base_commit=None)
                self.assertEqual(sha,s.current(root)["commit"])
                self.assertFalse(any((root/"pairs").glob("*.tmp")))
            # Simulated process restart; no live interpreter import necessary.
            self.assertEqual(sha,s.current(self.root)["commit"])


if __name__=="__main__":
    unittest.main()
