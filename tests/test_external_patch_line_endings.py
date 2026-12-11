"""Windows CRLF regression using real Git, no upstream download."""
import tempfile
import unittest
from pathlib import Path
from scripts.external_engines import _git,_prepare,_profile_matches,_pristine

class PatchLineEndingTests(unittest.TestCase):
    def test_crlf_patch_with_autocrlf_checkout(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);repo=root/"repo";repo.mkdir()
            _git(repo,"init","-q")
            _git(repo,"config","user.name","Fixture")
            _git(repo,"config","user.email","fixture@example.invalid")
            _git(repo,"config","core.autocrlf","true")
            source=repo/"source.py"
            source.write_bytes(b"old\r\n")
            _git(repo,"add","source.py");_git(repo,"commit","-qm","fixture")
            patch=root/"fix.patch"
            patch.write_bytes(b"diff --git a/source.py b/source.py\r\n--- a/source.py\r\n+++ b/source.py\r\n@@ -1,1 +1,1 @@\r\n-old\r\n+new\r\n")
            original=patch.read_bytes()
            self.assertTrue(_pristine(repo))
            self.assertFalse(_profile_matches(repo,(patch,)))
            self.assertTrue(_prepare(repo,(patch,)))
            self.assertTrue(_profile_matches(repo,(patch,)))
            self.assertEqual(source.read_text(),"new\n")
            self.assertEqual(patch.read_bytes(),original)
            self.assertFalse(_prepare(repo,(patch,)))
            source.write_bytes(b"unexpected\r\n")
            with self.assertRaises(SystemExit):_prepare(repo,(patch,))
            self.assertEqual(source.read_text(),"unexpected\n")

if __name__=="__main__":unittest.main()
