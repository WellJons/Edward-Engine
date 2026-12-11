"""Exercise bridge scheduling without the real SDK, cloud calls or Windows paths."""
import asyncio
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from types import ModuleType
import unittest
from unittest.mock import patch

class BridgeLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        sdk=ModuleType("astra_plugin_sdk")
        sdk.Plugin=object
        spec=importlib.util.spec_from_file_location("edward_bridge_test",Path(__file__).resolve().parents[1]/"providers/astra/edward_bridge.py")
        self.module=importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules,{"astra_plugin_sdk":sdk}):
            spec.loader.exec_module(self.module)
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name)
        for key,name in (("INBOX","inbox"),("WORK","processing"),("OUTBOX","outbox"),("READY","ready.json")):
            setattr(self.module,key,root/name)
        self.bridge=self.module.EdwardChronicles()
        self.addAsyncCleanup(self.bridge.on_shutdown)

    async def test_heartbeat_continues_during_one_generation(self):
        started=asyncio.Event()
        release=asyncio.Event()
        calls=[]
        async def generate(prompt):
            calls.append(prompt)
            started.set()
            await release.wait()
            return "answer"
        self.bridge.generate=generate
        self.bridge.start_bridge()
        m=self.module
        (m.INBOX/"test.json").write_text(json.dumps({"id":"test","prompt":"synthetic"}),encoding="utf-8")
        await asyncio.wait_for(started.wait(),5)
        await asyncio.sleep(1.2)
        first=json.loads(m.READY.read_text())
        await asyncio.sleep(1.2)
        second=json.loads(m.READY.read_text())
        self.assertTrue(second["busy"])
        self.assertGreater(second["time"],first["time"])
        release.set()
        for _ in range(30):
            if (m.OUTBOX/"test.json").exists():break
            await asyncio.sleep(.1)
        self.assertEqual(json.loads((m.OUTBOX/"test.json").read_text())["text"],"answer")
        self.assertEqual(calls,["synthetic"])

    async def test_finished_task_can_restart_without_replaying_claim(self):
        m=self.module
        self.bridge.start_bridge()
        old=self.bridge.bridge_task
        old.cancel()
        await asyncio.gather(old,return_exceptions=True)
        (m.WORK/"claimed.json").write_text("{}",encoding="utf-8")
        self.bridge.start_bridge()
        self.assertIsNot(old,self.bridge.bridge_task)
        await asyncio.sleep(1.2)
        self.assertTrue((m.WORK/"claimed.json").exists())
        self.assertFalse((m.OUTBOX/"claimed.json").exists())
        self.assertEqual(json.loads(m.READY.read_text())["status"],"ready")

    async def test_transient_heartbeat_write_error_does_not_stop_polling(self):
        m=self.module
        real=m.atomic_json
        failed=False
        def flaky(path,value):
            nonlocal failed
            if path==m.READY and not failed:
                failed=True
                raise PermissionError("test lock")
            real(path,value)
        with patch.object(m,"atomic_json",side_effect=flaky):
            self.bridge.start_bridge()
            await asyncio.sleep(1.2)
            self.assertTrue(failed)
            self.assertTrue(m.READY.exists())
            self.assertFalse(self.bridge.bridge_task.done())
