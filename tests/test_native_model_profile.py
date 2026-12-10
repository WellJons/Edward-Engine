import os
import unittest
from unittest.mock import patch
from integrations.concordia_local import installed_profile,local_endpoint
from integrations.adventure_turn_review import model_profile

class Client:
    def __init__(self,rows): self.rows=rows
    def list(self): return {"models":self.rows}

class ModelProfileTests(unittest.TestCase):
    def test_artifacts_not_mutable_tags(self):
        rows=[{"model":"test:latest","digest":"a"*64},
              {"model":"embedding:v1","digest":"sha256:"+"b"*64}]
        with patch.dict(os.environ,{"OLLAMA_HOST":"127.0.0.1:11434"}):
            first=installed_profile("test","embedding:v1",client=Client(rows))
            self.assertEqual(first["model"],"test:latest")
            self.assertEqual(first["embedding_digest"],"b"*64)
            self.assertEqual(model_profile({"diagnostic_model_mode":"local_ollama",
                                           "diagnostic_model_profile":first}),first)
            rows[1]["digest"]="c"*64
            self.assertNotEqual(first,installed_profile("test","embedding:v1",client=Client(rows)))
            with self.assertRaises(ValueError):
                installed_profile("missing","embedding:v1",client=Client(rows))
            with self.assertRaises(ValueError):
                installed_profile("test","embedding:v1",client=Client(rows+rows))
    def test_local_only(self):
        for endpoint in ("https://example.com","http://localhost:11434/api",
                         "http://localhost:11434/?x=y","http://user@localhost"):
            with patch.dict(os.environ,{"OLLAMA_HOST":endpoint}):
                with self.assertRaises(ValueError):
                    local_endpoint()
        with patch.dict(os.environ,{"OLLAMA_HOST":"http://[::1]:11434"}):
            self.assertEqual(local_endpoint(),"http://[::1]:11434")
    def test_unbound_real_profile_rejected(self):
        self.assertEqual(model_profile({}),{"mode":"fixture"})
        with self.assertRaises(ValueError):
            model_profile({"diagnostic_model_mode":"local_ollama"})
        with self.assertRaises(ValueError):
            model_profile({"diagnostic_model_mode":"fixture","diagnostic_model_profile":{"mode":"local_ollama"}})
