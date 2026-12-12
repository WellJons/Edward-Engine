"""Opt-in home PIN and separate native Astra status; no real inference."""
import argparse
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from local_web.server import App,validate_password
from local_web.launch import commands,main

class HomeAccessTests(unittest.TestCase):
    def test_password_default_not_weakened(self):
        for value in ("123456","abcdef","1234567","１２３４５６"):
            with self.assertRaises(ValueError):validate_password(value)
        validate_password("a-long-password")
        validate_password("123456",True)
        for value in ("12345","1234567","abcdef","１２３４５６"," 123456"):
            with self.assertRaises(ValueError):validate_password(value,True)

    def test_four_digit_local_pin(self):
        validate_password("0427",local_pin=True)
        for value in ("123","12345","abcd","１２３４"):
            with self.assertRaises(ValueError):validate_password(value,local_pin=True)
        with self.assertRaises(ValueError):validate_password("1234",True,local_pin=True)
        a=App(None,"0427",local_pin=True)
        with patch("local_web.server.time.monotonic",return_value=1):
            for _ in range(5):self.assertFalse(a.login("0000"))
            self.assertFalse(a.login("0427"))
        with patch("local_web.server.time.monotonic",return_value=302):
            self.assertTrue(a.login("0427"))

    def test_pin_global_throttle_expires(self):
        a=App(None,"123456",lan_pin=True)
        with patch("local_web.server.time.monotonic",return_value=1):
            for _ in range(5):self.assertFalse(a.login("000000"))
            self.assertFalse(a.login("123456"))
        with patch("local_web.server.time.monotonic",return_value=302):
            self.assertTrue(a.login("123456"))

    def test_native_health_does_not_enable_sandbox(self):
        a=App(None,"123456",native_astra_bridge=Path("bridge"))
        with patch("providers.astra.client.AstraClient.bridge_health",return_value={"status":"connected"}):
            self.assertEqual(a.native_provider_status()["connection"],"connected")
            self.assertEqual(a.provider_status()["kind"],"none")
            self.assertIsNone(a.astra)
            self.assertFalse(a.native_provider_status()["real_execution_verified"])

    def test_launch_passes_flags_to_server_only(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            a=argparse.Namespace(concordia_python=root/"python",model=None,embedding_model=None,
                astra_bridge=root/"bridge",astra_world=True,data=root/"data",port=8765,lan=True,lan_pin=True)
            server,worker=commands(a)
            self.assertIn("--lan-pin",server)
            self.assertIn("--native-astra-bridge",server)
            self.assertNotIn("--lan-pin",worker)
            self.assertNotIn("--astra-bridge",server)
            with patch("sys.argv",["launch","--fixture","--lan-pin","--check"]),patch("local_web.launch.preflight") as pre:
                with self.assertRaises(SystemExit):main()
                pre.assert_not_called()


class AstraProgressTests(unittest.TestCase):
    def test_native_progress_counts_only_current_request(self):
        import hashlib
        from providers.astra.client import AstraClient
        with tempfile.TemporaryDirectory() as folder:
            client=AstraClient(folder)
            prefix="asw-"+hashlib.sha256(b"current").hexdigest()[:16]+"-"
            other="asw-"+hashlib.sha256(b"other").hexdigest()[:16]+"-"
            for i in range(3):client.submit(prefix+str(i),"synthetic",scope="synthetic")
            client.submit(other+"0","unrelated",scope="synthetic")
            (client.root/"inbox"/(prefix+"0.json")).rename(client.root/"processing"/(prefix+"0.json"))
            (client.root/"inbox"/(prefix+"1.json")).rename(client.root/"outbox"/(prefix+"1.json"))
            self.assertEqual(client.world_progress("current"),{"submitted":3,"complete":1,"processing":1,"queued":1,"uncertain":0})
