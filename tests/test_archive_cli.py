import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class ArchiveCLITests(unittest.TestCase):
    def test_completed_scene_to_local_outbox(self):
        script=Path(__file__).resolve().parents[1]/'edward_director.py'
        with tempfile.TemporaryDirectory() as root:
            env=os.environ.copy()
            env['EDWARD_ROOT']=root
            env['PYTHONIOENCODING']='utf-8'
            def call(*args):
                run=subprocess.run([sys.executable,str(script),*args],env=env,
                    capture_output=True,text=True,encoding='utf-8',timeout=20)
                self.assertEqual(0,run.returncode,run.stdout+run.stderr)
                return json.loads(run.stdout[run.stdout.index('{'):])
            scene=call('runtime-rehearsal','--request','cli-archive-test')
            self.assertEqual('published',scene['phase'])
            archive=call('archive-rehearsal','--request','cli-archive-test')
            self.assertEqual('queued',archive['state'])
            self.assertFalse(archive['canonical_ack_allowed'])
            self.assertEqual(archive,call('archive-rehearsal','--request','cli-archive-test'))
            self.assertTrue((Path(root)/'synthetic-rehearsal'/'archive-outbox.sqlite3').exists())
