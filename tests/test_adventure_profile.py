"""Exercise real Git profile preparation without vendor or model dependencies."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from scripts.external_engines import _prepare, _profile_matches, _pristine


class ProfileTests(unittest.TestCase):
    def git(self, *args):
        return subprocess.check_output(["git",*args],cwd=self.repo,text=True)

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name)
        self.repo=root/"repo"
        self.repo.mkdir()
        self.git("init","-q")
        self.git("config","user.email","integration-test@example.invalid")
        self.git("config","user.name","Integration test")
        self.git("config","core.autocrlf","false")
        self.file=self.repo/"world.py"
        self.file.write_bytes(b"first\nsecond\n")
        self.git("add","world.py")
        self.git("commit","-qm","fixture")
        self.patch1=root/"first.patch"
        self.patch2=root/"second.patch"
        self.file.write_bytes(b"first\nsecond updated\n")
        self.patch1.write_bytes(self.git("diff","--unified=0").encode())
        self.git("add","world.py")
        self.file.write_bytes(b"first updated\nsecond updated\n")
        self.patch2.write_bytes(self.git("diff","--unified=0").encode())
        # Only the disposable fixture is reset.
        self.git("reset","--hard","HEAD")
        self.patches=(self.patch1,self.patch2)

    def test_exact_profile_and_repeat(self):
        self.assertTrue(_pristine(self.repo))
        self.assertFalse(_profile_matches(self.repo,self.patches))
        self.assertTrue(_prepare(self.repo,self.patches))
        self.assertEqual(self.file.read_bytes(),b"first updated\nsecond updated\n")
        self.assertTrue(_profile_matches(self.repo,self.patches))
        self.assertFalse(_prepare(self.repo,self.patches))
        self.assertEqual(self.git("diff","--cached","--name-only"),"")
        self.file.write_bytes(b"first updated\nsecond updated\nextra\n")
        self.assertFalse(_profile_matches(self.repo,self.patches))
        with self.assertRaises(SystemExit):
            _prepare(self.repo,self.patches)
        self.assertTrue(self.file.read_bytes().endswith(b"extra\n"))

    def test_refuse_unexpected_edit(self):
        self.file.write_bytes(b"user change\nsecond\n")
        with self.assertRaises(SystemExit):
            _prepare(self.repo,self.patches)
        self.assertEqual(self.file.read_bytes(),b"user change\nsecond\n")

    def test_bad_patch_does_not_mutate_pristine_worktree(self):
        self.patch2.write_bytes(b"not a patch\n")
        with self.assertRaises(subprocess.CalledProcessError):
            _prepare(self.repo,self.patches)
        self.assertTrue(_pristine(self.repo))
