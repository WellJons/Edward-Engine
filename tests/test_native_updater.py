"""Native release updater: actual local Git clone/selection, no network or app."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from tools import edward_update as u

class NativeUpdateTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.remote=self.root/"fixture-origin";self.remote.mkdir()
        self.release=self.root/"director";self.release.mkdir()
        for name,value in (("ROOT",self.release),("GIT_URL",str(self.remote))):
            p=patch.object(u,name,value);p.start();self.addCleanup(p.stop)
        self.git("init","-b","main")
        self.git("config","user.name","Fixture");self.git("config","user.email","fixture@example.invalid")
        for path in ("local_web/launch.py","scripts/external_engines.py",".gitmodules"):
            file=self.remote/path;file.parent.mkdir(parents=True,exist_ok=True)
            file.write_text("# Fixture, never execute\n",encoding="utf-8")
        manifest={"engines":{"concordia":{"commit":"a"*40,"path":"vendor/concordia"},
                             "talemate":{"commit":"b"*40,"path":"vendor/talemate"}}}
        (self.remote/"external-engines.lock.json").write_text(json.dumps(manifest),encoding="utf-8")
        self.git("add",".")
        for name,sha in (("concordia","a"*40),("talemate","b"*40)):
            self.git("update-index","--add","--cacheinfo","160000,"+sha+",vendor/"+name)
        self.git("commit","-qm","first");self.first=self.git("rev-parse","HEAD")
        (self.remote/"local_web/launch.py").write_text("# New fixture\n",encoding="utf-8")
        self.git("add","local_web/launch.py");self.git("commit","-qm","second")
        self.second=self.git("rev-parse","HEAD")
    def tearDown(self):self.temp.cleanup()
    def git(self,*args):return u.git(*args,cwd=self.remote)
    def pointer(self):return json.loads((self.release/"current.json").read_text(encoding="utf-8"))
    def test_exact_native_download_and_pointer_rollback(self):
        old_zip=self.release/"releases"/self.first;old_zip.mkdir(parents=True)
        (old_zip/"legacy.py").write_text("legacy",encoding="utf-8")
        save=self.release/"save.sqlite3";save.write_bytes(b"untouched")
        a=u.install_native(self.first)
        self.assertEqual(self.pointer(),{"commit":self.first,"path":str(a.resolve()),"kind":"native_git"})
        self.assertTrue((a/".git").is_dir())
        self.assertEqual((a/"local_web/launch.py").read_text(encoding="utf-8"),"# Fixture, never execute\n")
        b=u.install_native(self.second)
        self.assertNotEqual(a,b);self.assertEqual(self.pointer()["commit"],self.second)
        u.select_native(self.first)
        self.assertEqual(self.pointer()["commit"],self.first)
        self.assertTrue(b.is_dir());self.assertEqual(save.read_bytes(),b"untouched")
        self.assertTrue((old_zip/"legacy.py").exists())
        self.assertEqual(u.install_native(self.first),a)
        (b/"local_web/launch.py").write_text("local edits",encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"Tracked native release"):
            u.select_native(self.second)
        self.assertEqual(self.pointer()["commit"],self.first)
        self.assertEqual((b/"local_web/launch.py").read_text(encoding="utf-8"),"local edits")
    def test_invalid_or_missing_revision_preserves_pointer(self):
        u.install_native(self.first);before=self.pointer()
        with self.assertRaises(ValueError):u.select_native("../escape")
        with self.assertRaises(ValueError):u.select_native("c"*40)
        self.assertEqual(self.pointer(),before)

if __name__=="__main__":unittest.main()
