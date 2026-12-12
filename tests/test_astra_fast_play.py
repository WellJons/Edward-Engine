"""Fast synthetic play: no extra model invocation, no strict timeline downgrade."""
import asyncio
import argparse
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch,Mock
from local_web.fast_play import EVIDENCE,eligible,select
from local_web.store import Store,Conflict
from local_web.native_review import advance
from local_web.native_worker import narrative_local
from local_web.launch import reviewer_command

class FastPlayTests(unittest.TestCase):
    def test_strict_timeline_cannot_be_downgraded(self):
        with tempfile.TemporaryDirectory() as folder:
            s=Store(Path(folder)/"test.sqlite3")
            s.enable_native()
            eligible(s)
            s.enable_quality()
            with self.assertRaises(Conflict):eligible(s)

    def test_select_only_foreground_native_results(self):
        def entry(i,kind,actor,loc):
            return {"id":i,"kind":kind,"actor":actor,"location_id":loc,"clock":"00:00","tick":1,"text":"fixture"}
        action=entry(1,"player_action","Player","gate")
        entries=[entry(2,"scene_resolution","Player","gate"),entry(3,"npc_resolution","Mera","gate"),
                 entry(4,"npc_resolution","Bramm","store"),entry(5,"arrival","Mera","gate")]
        packet={"world":{},"action":"Inspect","entries":[{"entry":e,"hash":str(e["id"])} for e in entries]}
        with patch("integrations.adventure_turn_review.validate_candidate",return_value=packet),patch("integrations.adventure_turn_review.ledger",return_value=({"player":"Player"},[action])),patch("integrations.adventure_turn_review.model_profile",return_value={"mode":"astra_shared_synthetic"}):
            self.assertEqual(select({},None),{2:"2",3:"3"})
            packet["entries"]=[{"entry":entries[1],"hash":"3"}]
            self.assertEqual(select({},None),{3:"3"})
            packet["entries"]=[{"entry":entries[2],"hash":"4"}]
            with self.assertRaises(ValueError):select({},None)
            packet["entries"]=[{"entry":entry(2,"scene_resolution","Player","store"),"hash":"2"},
                               {"entry":entries[1],"hash":"3"}]
            with self.assertRaises(ValueError):select({},None)
            packet["action"]=None
            with self.assertRaises(ValueError):select({},None)

    def test_world_only_requires_explicit_command_and_native_npc_source(self):
        def entry(i,kind,actor):
            return {"id":i,"kind":kind,"actor":actor,"location_id":"gate","clock":"00:00","tick":1,"text":"fixture"}
        packet={"world":{},"action":None,"entries":[{"entry":entry(3,"npc_resolution","Mera"),"hash":"3"}]}
        with patch("integrations.adventure_turn_review.validate_candidate",return_value=packet),patch("integrations.adventure_turn_review.ledger",return_value=({"player":"Player"},[])),patch("integrations.adventure_turn_review.model_profile",return_value={"mode":"astra_shared_synthetic"}):
            with self.assertRaises(ValueError):select({},{"base":True})
            self.assertEqual(select({},{"base":True},world_only=True),{3:"3"})
            packet["entries"]=[]
            with self.assertRaises(ValueError):select({},{"base":True},world_only=True)

    def test_story_mode_requires_existing_native_timeline_and_no_pending_switch(self):
        import uuid
        with tempfile.TemporaryDirectory() as folder:
            s=Store(Path(folder)/"test.sqlite3")
            s.enable_native()
            s.configure_story_play(True)
            with self.assertRaises(Conflict):s.send("chronicles",str(uuid.uuid4()),"Продолжай",command="continue_world")
            s.send("chronicles",str(uuid.uuid4()),"Inspect")
            with self.assertRaises(Conflict):s.configure_story_play(False)

    def test_existing_world_job_is_advanced_without_provider(self):
        row={"stage":"world_review","request_id":"r"}
        with patch("local_web.native_review.Jobs") as jobs,patch("local_web.fast_play.eligible"),patch("local_web.fast_play.approve_pending") as approve:
            jobs.return_value.current.return_value=row
            self.assertEqual(asyncio.run(advance(Mock(),scene_factory=Mock(),fast_play=True)),"approved")
            approve.assert_called_once()
            self.assertEqual(asyncio.run(advance(Mock(),scene_factory=Mock())),"world_review")
            approve.assert_called_once()

    def test_worker_reuses_exact_source_without_astra_rewrite(self):
        row={"candidate":{},"approval":{"packet":{"evidence":EVIDENCE}}}
        with patch("integrations.adventure_narrative_context.export_context",return_value={}),patch("local_web.fast_play.exact_draft",return_value={"fixture":"draft"}) as exact,patch("local_web.astra_narrator.draft_from_context") as astra:
            self.assertEqual(narrative_local(row,None,{"astra_world":True,"narrator":"astra"}),{"fixture":"draft"})
            exact.assert_called_once_with({})
            astra.assert_not_called()

    def test_story_play_calls_existing_narrator_once_and_preserves_exact_fallback(self):
        from providers.astra.client import ProviderError,ProviderPending
        row={"candidate":{},"approval":{"packet":{"evidence":EVIDENCE}}}
        cfg={"astra_world":True,"astra_story_play":True,"narrator":"astra","bridge":"bridge"}
        with patch("integrations.adventure_narrative_context.export_context",return_value={}),patch("local_web.fast_play.exact_draft",return_value={"fixture":"source"}) as exact,patch("local_web.astra_narrator.draft_from_context",return_value={"fixture":"prose"}) as astra:
            self.assertEqual(narrative_local(row,None,cfg),{"fixture":"prose"})
            astra.assert_called_once_with({},bridge="bridge",style_version=3)
            exact.assert_not_called()
            astra.side_effect=ProviderPending("pending")
            with self.assertRaises(ProviderPending):narrative_local(row,None,cfg)
            astra.side_effect=ProviderError("failed")
            self.assertEqual(narrative_local(row,None,cfg),{"fixture":"source"})

    def test_new_story_delivery_uses_exact_native_prose_without_model_rewrite(self):
        row={"candidate":{},"approval":{"packet":{"evidence":EVIDENCE}}}
        cfg={"astra_world":True,"astra_story_play":True,"story_delivery":"native",
             "narrator":"astra","bridge":"bridge"}
        with patch("integrations.adventure_narrative_context.export_context",return_value={}),patch("local_web.fast_play.exact_draft",return_value={"fixture":"source"}) as exact,patch("local_web.astra_narrator.draft_from_context") as astra:
            self.assertEqual({"fixture":"source"},narrative_local(row,None,cfg))
            exact.assert_called_once_with({})
            astra.assert_not_called()

    def test_story_prose_receipt_preserves_native_action_and_npc_text(self):
        from copy import deepcopy
        from core.turns import digest
        from local_web.fast_play import exact_draft
        from local_web.native_review import source_receipt,SemanticReviewRequired
        from local_web.astra_narrator import _plan
        def entry(i,kind,actor,text):
            return {"id":i,"kind":kind,"actor":actor,"location_id":"gate","clock":"00:00","tick":1,"text":text}
        packet={"scope":"synthetic","run_id":"integration-test-prose","revision":1,"minute":0,"viewer":"Ed",
            "action":entry(1,"player_action","Ed","Inspect the gate."),
            "consequences":[entry(2,"scene_resolution","Ed","The gate is locked."),entry(3,"npc_resolution","Mera","Mera says no.")]}
        turn={"packet":packet,"hash":digest(packet)}
        context_packet={"scope":"synthetic","prior":[],"turn":turn}
        context={"packet":context_packet,"hash":digest(context_packet)}
        _,_,rewrite,prompt=_plan(context,style_version=3)
        self.assertEqual(rewrite,[2])
        self.assertIn("Режиссёрская подача",prompt)
        draft=exact_draft(context)
        draft["blocks"][0]["text"]="The gate will not open."
        row={"stage":"narrative_review","candidate":{},"approval":{"packet":{"evidence":EVIDENCE}},
             "policy":{"astra_story_play":True},"draft":draft}
        with patch("integrations.adventure_narrative_context.export_context",return_value=context):
            with self.assertRaises(SemanticReviewRequired):source_receipt(row,None)
            receipt=source_receipt(row,None,story_play=True)
            self.assertIn("no independent semantic review",receipt["packet"]["evidence"])
            self.assertEqual(receipt["packet"]["draft"],draft)
            for mutation in ("npc","action","history"):
                bad=deepcopy(row)
                if mutation=="npc":bad["draft"]["blocks"][1]["text"]="Mera agrees."
                elif mutation=="action":bad["draft"]["player_action"]="Break the gate."
                else:bad["draft"]["history_hash"]="f"*64
                with self.assertRaises(SemanticReviewRequired):source_receipt(bad,None,story_play=True)
            with self.assertRaises(SemanticReviewRequired):source_receipt(row|{"policy":{}},None,story_play=True)

    def test_story_timeout_publishes_exact_source_without_retry(self):
        from providers.astra.client import ProviderPending
        row={"candidate":{},"approval":{"packet":{"evidence":EVIDENCE}},"stage":"drafting","updated_at":"2000-01-01T00:00:00+00:00"}
        cfg={"astra_world":True,"astra_story_play":True,"narrator":"astra","bridge":"bridge"}
        with patch("integrations.adventure_narrative_context.export_context",return_value={}),patch("local_web.fast_play.exact_draft",return_value={"fixture":"source"}),patch("local_web.astra_narrator.draft_from_context",side_effect=ProviderPending("pending")):
            self.assertEqual(narrative_local(row,None,cfg),{"fixture":"source"})

    def test_fast_reviewer_starts_automatically(self):
        a=argparse.Namespace(talemate_python=None,astra_fast_play=True,data=Path("data"))
        with patch("local_web.launch.talemate_python",return_value=Path("python")):
            self.assertIn("--astra-fast-play",reviewer_command(a))
