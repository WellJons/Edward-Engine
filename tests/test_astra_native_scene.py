"""Shared Astra receives ONLY approved Ed-view, never private native truth."""
import copy
import unittest
from unittest.mock import patch

from core.turns import digest
from providers.astra.client import ProviderError,ProviderPending
from providers.astra import native_scene as s


def entry(ident,kind,text,*,actor="Ed"):
    return {"id":ident,"kind":kind,"actor":actor,"location_id":"gate",
            "clock":"evening","tick":1,"text":text}


def fixture_pair(*,two=False):
    first={"scope":"synthetic","run_id":"integration-test-astra-first",
           "viewer":"Ed","minute":10,"revision":1,
           "action":entry(1,"player_action","I approach the ferry gate."),
           "consequences":[entry(2,"scene_resolution","A guard stands by the ferry.")]}
    turns=[{"packet":first,"hash":digest(first)}]
    if two:
        second={"scope":"synthetic","run_id":"integration-test-astra-second",
                "viewer":"Ed","minute":20,"revision":2,
                "action":entry(3,"player_action","I ask who controls the ferry."),
                "consequences":[
                    entry(4,"scene_resolution","The watch captain is at the ferry."),
                    entry(5,"npc_resolution","— I am the captain. — Oren.",
                          actor="Oren")]}
        turns.append({"packet":second,"hash":digest(second)})
    return {"sha256":digest(["synthetic-pair",len(turns)]),
            "packet":{"turns":turns,
                       "world":{"hidden_npc_dossier":"ASSASSINATION_SECRET_7",
                                "faction_plans":"COUP_SECRET_8"},
                       "native_scene":{"shared_context":"NPC_PRIVATE_MEMORY_9"}}}


class FakeAstra:
    isolated_context=False

    def __init__(self):
        self.sent={}
        self.response=None

    def submit(self,ident,prompt,*,scope):
        if ident in self.sent and self.sent[ident]!=(prompt,scope):
            raise AssertionError("Astra request ID changed payload")
        self.sent[ident]=(prompt,scope)
        return "queued"

    def json_result(self,ident,timeout=0):
        if self.response is None:
            raise ProviderPending("No local Astra response yet")
        return copy.deepcopy(self.response)


class AstraNativeSceneTests(unittest.TestCase):
    def setUp(self):
        self.pair=fixture_pair(two=True)
        self.client=FakeAstra()
        self.valid=patch("integrations.adventure_talemate_checkpoint.validate_session",
                         side_effect=lambda pair:pair["packet"])
        self.valid.start()
        self.addCleanup(self.valid.stop)

    def fake_response(self):
        p=self.pair["packet"]["turns"][-1]
        return {"turn_hash":p["hash"],"blocks":[
            {"id":4,"text":"Перед тобой у переправы стоит капитан стражи."},
            {"id":5,"text":"— I am the captain. — Oren."}]}

    def test_only_approved_player_view_crosses_shared_astra(self):
        sent=s.submit(self.client,self.pair)
        self.assertFalse(sent["publication_allowed"])
        self.assertEqual("synthetic",sent["scope"])
        self.assertEqual("queued",sent["state"])
        self.assertEqual(1,len(self.client.sent))
        req,payload=next(iter(self.client.sent.items()))
        prompt,scope=payload
        self.assertEqual("synthetic",scope)
        self.assertIn("The watch captain is at the ferry.",prompt)
        self.assertIn("I approach the ferry gate.",prompt)
        for secret in ("ASSASSINATION_SECRET_7","COUP_SECRET_8",
                       "NPC_PRIVATE_MEMORY_9","hidden_npc_dossier",
                       "faction_plans","native_scene"):
            with self.subTest(secret=secret):
                self.assertNotIn(secret,prompt)
        self.assertEqual(sent,s.submit(self.client,self.pair))

    def test_draft_only_then_human_review_then_exact_player_readout(self):
        self.client.response=self.fake_response()
        submitted=s.submit(self.client,self.pair)
        received=s.receive(self.client,self.pair)
        self.assertEqual(submitted["request"],received["request"])
        self.assertEqual("needs_independent_review",received["status"])
        self.assertFalse(received["publication_allowed"])
        draft=received["draft"]
        self.assertFalse(draft["world_changed"])
        self.assertFalse(draft["history_committed"])
        self.assertEqual(2,len(draft["blocks"]))
        self.assertEqual(self.fake_response()["blocks"][1]["text"],
                         draft["blocks"][1]["text"])
        self.assertEqual(digest(self.pair["packet"]["turns"][:-1]),
                         draft["history_hash"])
        with self.assertRaises(ProviderError):
            s.approve(self.pair,draft,reviewed_hash="deadbeef",
                      evidence="I independently read every fictional event.")
        approved=s.approve(self.pair,draft,reviewed_hash=received["draft_hash"],
            evidence="Independent operator verified every fact and preserved Ed's agency.")
        self.assertEqual(approved["readout"],s.readout(self.pair,approved["receipt"]))
        self.assertEqual("approved_readout",approved["readout"]["status"])
        self.assertEqual(2,approved["readout"]["revision"])

    def test_model_cannot_rewrite_npc_or_invent_event_or_change_turn(self):
        self.client.response=self.fake_response()
        def bad(mutator):
            response=self.fake_response()
            mutator(response)
            self.client.response=response
            with self.assertRaises((ValueError,ProviderError)):
                s.receive(self.client,self.pair)
        bad(lambda x:x["blocks"][1].update(text="— I execute Ed. — Oren."))
        bad(lambda x:x["blocks"].append({"id":6,"text":"An army appears."}))
        bad(lambda x:x.update(turn_hash="a"*64))
        bad(lambda x:x.update(world_facts={"coup":True}))
        bad(lambda x:x["blocks"][0].update(id=7))

    def test_no_private_agenda_even_if_false_claimed_provider_isolated(self):
        evil=FakeAstra()
        evil.isolated_context=True
        with self.assertRaises(ProviderError):
            s.submit(evil,self.pair)
        self.assertFalse(evil.sent)
        changed=copy.deepcopy(self.pair)
        changed["packet"]["turns"][-1]["packet"]["viewer"]="OtherPlayer"
        changed["packet"]["turns"][-1]["hash"]=digest(
            changed["packet"]["turns"][-1]["packet"])
        with self.assertRaises((ValueError,ProviderError)):
            s.public_view(changed)

    def test_resumes_same_prompt_after_bridge_pending_and_rejects_stale_pairs(self):
        req=s.submit(self.client,self.pair)["request"]
        with self.assertRaises(ProviderPending):
            s.receive(self.client,self.pair)
        self.client.response=self.fake_response()
        self.assertEqual(req,s.receive(self.client,self.pair)["request"])
        assert len(self.client.sent)==1
        earlier=fixture_pair(two=False)
        self.assertNotEqual(req,s.request_id(earlier))
        with self.assertRaises((ValueError,ProviderError)):
            s.receive(self.client,earlier)


if __name__=="__main__":
    unittest.main()
