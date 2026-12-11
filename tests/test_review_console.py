"""Operator attestations are explicit and use the exact exported proposal."""
import unittest
from unittest.mock import patch,AsyncMock
from core.turns import digest
from local_web.review_console import accept,verify_export
from local_web.store import Conflict


class ReviewConsoleTests(unittest.IsolatedAsyncioTestCase):
    async def test_no_model_pass_is_an_implicit_attestation(self):
        with patch("local_web.review_console.verify_export") as verify:
            with self.assertRaises(ValueError):
                await accept(None,{},attest=False,evidence_text="An explicitly reviewed scene.")
            with self.assertRaises(ValueError):
                await accept(None,{},attest=True,evidence_text="OK")
            verify.assert_not_called()
    async def test_world_decision_binds_candidate_and_report(self):
        p={"gate":"world","request":"fixture","candidate":{"sha256":"candidate"},
           "report":{"hash":"report"}}
        with patch("local_web.review_console.verify_export",return_value=p), \
             patch("local_web.world_review_queue.WorldQueue.accept",return_value={"sha256":"approval"}) as approve:
            result=await accept(None,{},attest=True,evidence_text="Reviewed full diagnostic world and visibility.")
            approve.assert_called_once_with("fixture",evidence_text="Reviewed full diagnostic world and visibility.",
                expected_candidate="candidate",expected_report="report")
            self.assertEqual(result["status"],"world_approved")
            self.assertFalse(result["canonical"])
    async def test_plan_and_narrative_use_existing_gate_functions(self):
        p={"gate":"plan","request":"fixture","proposal":{"hash":"proposal"}}
        profile={"fixture":"critic"}
        with patch("local_web.review_console.verify_export",return_value=p), \
             patch("local_web.native_planner.accept",return_value=1) as plan:
            result=await accept(None,{},attest=True,evidence_text="Reviewed source obligations and plan.",critic_profile=profile)
            plan.assert_called_once_with(None,"fixture",p["proposal"],profile=profile)
            self.assertEqual(result["attempt"],1)
        p={"gate":"narrative","request":"fixture","brief":{"hash":"brief"},"draft":{"blocks":[]},
           "inputs":{"witnesses":[]},"plan":{"direction":{},"continuity":{}},
           "report":{"packet":{"assessment":{"fixture":True},"witness_performance":[]}}}
        scene=lambda:None
        with patch("local_web.review_console.verify_export",return_value=p), \
             patch("local_web.native_quality.publish_reviewed",new_callable=AsyncMock) as publish:
            publish.return_value={"revision":1,"canonical":False}
            result=await accept(None,{},attest=True,evidence_text="Reviewed every semantic judgment in the exact report.",scene_factory=scene)
            self.assertEqual(result["revision"],1)
            publish.assert_awaited_once()
            args,kw=publish.call_args
            self.assertEqual(args[:3],(None,"fixture",p["inputs"]))
            self.assertEqual(args[3]["draft_hash"],digest(p["draft"]))
            self.assertEqual(args[3]["brief_hash"],"brief")
            self.assertEqual(args[3]["judgment"]["assessment"],p["report"]["packet"]["assessment"])
            self.assertIs(kw["scene_factory"],scene)
    def test_tampered_and_stale_exports_are_not_accepted(self):
        p={"scope":"synthetic","request":"fixture","gate":"world"}
        with self.assertRaises(ValueError):verify_export(None,{"packet":p,"hash":"wrong"})
        with patch("local_web.review_console.snapshot",return_value={"packet":p|{"gate":"plan"},"hash":"new"}):
            with self.assertRaises(Conflict):verify_export(None,{"packet":p,"hash":digest(p)})
