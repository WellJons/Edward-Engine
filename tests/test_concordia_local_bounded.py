"""Bounded local NPC transport, no model server required."""
import json
import sys
import types
import unittest
from unittest.mock import patch
from integrations.concordia_local import _text,_choice,_timings,NPC_TOKEN_LIMIT,CHOICE_ATTEMPTS

class FakeClient:
    def __init__(self,*responses):self.responses=list(responses);self.calls=[]
    def chat(self,**kwargs):
        self.calls.append(kwargs)
        return {"message":{"content":self.responses.pop(0),"thinking":"private reasoning must never be returned"}}

class BoundedNativeModelTests(unittest.TestCase):
    def text(self,client,**kw):
        return _text(client,"qwen3:4b","system","NPC prompt",**({"max_tokens":5000,"terminators":["\n"],"temperature":.5,"top_p":.95,"top_k":64,"seed":7}|kw))
    def test_metrics_never_include_content(self):
        events=[]
        _timings({"total_duration":2500000000,"load_duration":1000000000,"eval_count":42,"response":"private","embeddings":[[1]],"prompt_eval_count":True},"chat",events.append)
        self.assertEqual(events,["chat provider total_duration=2.500s load_duration=1.000s eval_count=42"])
        self.assertEqual(self.text(FakeClient("answer"),telemetry=events.append),"answer")
        self.assertEqual(events[-1],"chat provider ")
    def test_limit_no_think_seed_and_stop(self):
        client=FakeClient("NPC action")
        self.assertEqual(self.text(client),"NPC action")
        call=client.calls[0]
        self.assertIs(call["think"],False)
        self.assertFalse(call["stream"])
        self.assertEqual(call["messages"][0],{"role":"system","content":"system"})
        self.assertEqual(call["messages"][1]["role"],"user")
        self.assertTrue(call["messages"][1]["content"].endswith("/no_think"))
        self.assertEqual(call["options"]["num_predict"],NPC_TOKEN_LIMIT)
        self.assertEqual(call["options"]["stop"],["\n"])
        self.assertEqual(call["options"]["seed"],7)
        self.assertEqual(call["keep_alive"],"10m")
        client=FakeClient("Short")
        self.text(client,max_tokens=20)
        self.assertEqual(client.calls[0]["options"]["num_predict"],20)
    def test_explicit_instruct_no_thinking_control(self):
        client=FakeClient("I am feeling calm.")
        self.assertEqual(_text(client,"qwen3:4b-instruct","system","NPC prompt",max_tokens=64,terminators=(),temperature=.5,top_p=.95,top_k=64,seed=None),"I am feeling calm.")
        self.assertNotIn("think",client.calls[0])
        self.assertEqual(client.calls[0]["messages"][1]["content"],"NPC prompt")
    def test_reasoning_not_forwarded(self):
        self.assertEqual(self.text(FakeClient("<think>private</think> action")),"action")
        with self.assertRaises(ValueError):self.text(FakeClient("<think>unfinished"))
        with self.assertRaises(ValueError):self.text(FakeClient("leaked reasoning</think> action"))
        with self.assertRaises(ValueError):self.text(FakeClient(""))
    def test_constrained_choice_retries_and_exact_output(self):
        c=FakeClient('{"choice":true}','{"choice":99}','{"choice":1}')
        self.assertEqual(_choice(c,"qwen3:4b","system","Choose",["a","b"],seed=4),(1,"b",{"attempts":3}))
        self.assertEqual(len(c.calls),CHOICE_ATTEMPTS)
        self.assertEqual(c.calls[0]["format"]["properties"]["choice"]["enum"],[0,1])
        self.assertEqual(c.calls[0]["options"]["num_predict"],64)
        self.assertEqual(c.calls[2]["options"]["seed"],6)
    def test_invalid_choices_stop_without_fabrication(self):
        mod=types.ModuleType("concordia.language_model.language_model")
        class InvalidResponseError(Exception):pass
        mod.InvalidResponseError=InvalidResponseError
        c=FakeClient(*['{"choice":-1}']*CHOICE_ATTEMPTS)
        with patch.dict(sys.modules,{mod.__name__:mod}),self.assertRaises(InvalidResponseError):
            _choice(c,"qwen3:4b","system","Choose",["a","b"],seed=None)
        self.assertEqual(len(c.calls),CHOICE_ATTEMPTS)

if __name__=="__main__":unittest.main()
