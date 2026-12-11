"""Read-only launch checks and opt-in planner handoff, no model/network."""
import argparse
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from core.turns import digest
from local_web.jobs import Jobs
from local_web.store import Store
from local_web.launch import preflight,main,planner_command
from local_web.planner_queue import PlannerQueue,tick
from local_web.quality_queue import QualityQueue


class LaunchReadinessTests(unittest.TestCase):
    def config(self,folder):
        return argparse.Namespace(data=Path(folder)/"new-data",
            concordia_python=Path(folder)/"native"/"python",
            talemate_python=None,history_python=Path(folder)/"tale"/"python",
            model="world",embedding_model="embed",planner_model="planner",
            critic_model="critic",world_model="critic",history_embedding="embed",
            astra_bridge=Path(folder)/"bridge",auto_plan=True,history_layered=False)

    def test_preflight_checks_configured_artifacts_and_bridge_without_session(self):
        with tempfile.TemporaryDirectory() as folder:
            a=self.config(folder)
            pairs=[["world","embed"],["planner","planner"],["critic","critic"],["embed","embed"]]
            with patch("local_web.launch.preflight_local") as engines, \
                 patch("local_web.launch.subprocess.run") as run, \
                 patch("providers.astra.client.AstraClient.bridge_health",return_value={"status":"connected"}), \
                 patch("providers.astra.client.AstraClient.submit") as submit:
                run.return_value.stdout=json.dumps([{} for _ in pairs])
                preflight(a)
                engines.assert_called_once_with(concordia=a.concordia_python,talemate=a.history_python)
                self.assertEqual(json.loads(run.call_args.args[0][-1]),pairs)
                submit.assert_not_called()
                self.assertFalse(a.data.exists())
                self.assertFalse(a.astra_bridge.exists())
            with patch("local_web.launch.preflight_local"), \
                 patch("local_web.launch.subprocess.run") as run, \
                 patch("providers.astra.client.AstraClient.bridge_health",return_value={"status":"stale"}):
                run.return_value.stdout=json.dumps([{} for _ in pairs])
                with self.assertRaisesRegex(ValueError,"bridge is not ready"):preflight(a)
            self.assertIn("--auto-plan-critic",planner_command(a))
            self.assertEqual(planner_command(a)[planner_command(a).index("--auto-plan-critic")+1],"critic")

    def test_second_critic_preflight_rejects_alias_of_another_model(self):
        from local_web.launch import delegated_command
        with tempfile.TemporaryDirectory() as folder:
            a=self.config(folder);a.final_review_model="final"
            profiles=[{"model_digest":x*64} for x in ("a","b","c","d","c")]
            with patch("local_web.launch.preflight_local"), \
                 patch("local_web.launch.subprocess.run") as run, \
                 patch("providers.astra.client.AstraClient.bridge_health",return_value={"status":"connected"}):
                run.return_value.stdout=json.dumps(profiles)
                with self.assertRaisesRegex(ValueError,"distinct installed model"):
                    preflight(a)
                profiles[-1]={"model_digest":"e"*64}
                run.return_value.stdout=json.dumps(profiles)
                preflight(a)
            cmd=delegated_command(a)
            self.assertEqual(cmd[0],str(a.history_python))
            self.assertIn("--allow-synthetic-publication",cmd)
            self.assertIn("final",cmd)

    def test_invalid_delegated_final_configuration_stops_before_preflight(self):
        with tempfile.TemporaryDirectory() as folder:
            py=Path(folder)/"python";py.touch()
            with patch("sys.argv",["launch","--fixture","--quality","--final-review-model","final","--concordia-python",str(py)]), \
                 patch("local_web.launch.preflight") as check:
                with self.assertRaises(SystemExit):main()
                check.assert_not_called()

    def test_check_does_not_open_store_or_prompt_password(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            py=root/"python";py.touch()
            data=root/"new-data"
            with patch("sys.argv",["launch","--check","--fixture","--data",str(data),"--concordia-python",str(py)]), \
                 patch("local_web.launch.preflight") as check, \
                 patch("local_web.launch.Store") as store, \
                 patch("local_web.launch.getpass.getpass") as password, \
                 patch("local_web.launch.subprocess.Popen") as start:
                main()
                check.assert_called_once()
                store.assert_not_called();password.assert_not_called();start.assert_not_called()
                self.assertFalse(data.exists())

    def test_invalid_auto_plan_configuration_stops_before_preflight(self):
        with tempfile.TemporaryDirectory() as folder:
            py=Path(folder)/"python";py.touch()
            with patch("sys.argv",["launch","--fixture","--quality","--auto-plan","--concordia-python",str(py)]), \
                 patch("local_web.launch.preflight") as check:
                with self.assertRaises(SystemExit):main()
                check.assert_not_called()


class AutoPlanTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.temp.name)/"test.sqlite3")
        self.store.enable_native();self.store.enable_quality()
        self.req=str(uuid4())
        self.store.send("chronicles",self.req,"Chosen human action")
        self.jobs=Jobs(self.store);self.jobs.begin(self.req,{"fixture":True})
        self.jobs.move(self.req,"proposing","world_review",artifact={"fixture":"candidate"})
        self.jobs.move(self.req,"world_review","approved",artifact={"fixture":"approval"})
        self.jobs.move(self.req,"approved","drafting")
        self.draft={"blocks":[{"text":"An actual scene fixture."}]}
        self.jobs.move(self.req,"drafting","narrative_review",artifact=self.draft)
        self.planner={"fixture":"planner"};self.critic={"fixture":"critic"}
        self.brief={"hash":"brief","packet":{"direction":{},"continuity":{}}}
        self.evidence={"hash":"evidence"}
        self.inputs={"witnesses":[],"motifs":[]}
        self.plan={"direction":{},"continuity":{}}
        self.packet={"scope":"synthetic","request":self.req,"status":"plan_proposal",
            "publication_allowed":False,"world_changed":False,"evidence_hash":"evidence",
            "draft_hash":digest(self.draft),"brief_hash":"brief","inputs":self.inputs,"plan":self.plan}
        q=PlannerQueue(self.store)
        q.begin(self.req,digest(self.draft),self.planner)
        q.finish(self.req,digest(self.draft),"ready",{"packet":self.packet,"hash":digest(self.packet)})

    def tearDown(self):self.temp.cleanup()

    def forbidden(self):raise AssertionError("Saved plan must not trigger new inference")

    def test_saved_plan_requires_opt_in_and_enqueues_once_without_publication(self):
        self.assertEqual(tick(self.store,self.planner,model_factory=self.forbidden),"ready")
        self.assertIsNone(QualityQueue(self.store).current())
        restored=Store(self.store.path)
        self.assertEqual(tick(restored,{"fixture":"other"},model_factory=self.forbidden,
            auto_plan_profile=self.critic),"configuration_mismatch")
        row=Jobs(restored).current()
        with patch("local_web.native_planner.snapshot",return_value=(row,{}, {},None,self.evidence)), \
             patch("local_web.native_arc_catalog.guidance",return_value=None), \
             patch("local_web.native_planner.project_for_planner",return_value={}), \
             patch("local_web.native_planner.validate_inputs",return_value=self.inputs), \
             patch("local_web.native_planner.build_brief",return_value=self.brief), \
             patch("local_web.native_quality.pending_context",return_value=(row,{},self.brief)), \
             patch("core.direction.validate_direction"),patch("core.continuity.validate_continuity"):
            self.assertEqual(tick(restored,self.planner,model_factory=self.forbidden,
                auto_plan_profile=self.critic),"critic_queued")
            self.assertEqual(tick(restored,self.planner,model_factory=self.forbidden,
                auto_plan_profile=self.critic),"critic_active")
        attempt=QualityQueue(restored).current()
        self.assertEqual(attempt["attempt"],1)
        self.assertEqual(attempt["profile"],self.critic)
        self.assertEqual(attempt["stage"],"queued")
        self.assertEqual(Jobs(restored).current()["stage"],"narrative_review")
        self.assertIsNone(restored.native_base())

    def test_changed_evidence_stops_automatic_handoff(self):
        with patch("local_web.native_planner.snapshot",return_value=(self.jobs.current(),{}, {},None,{"hash":"changed"})):
            self.assertEqual(tick(self.store,self.planner,model_factory=self.forbidden,
                auto_plan_profile=self.critic),"changed")
        self.assertIsNone(QualityQueue(self.store).current())
        self.assertIsNone(self.store.native_base())


class LocalModelWorldProposalTests(unittest.TestCase):
    def setUp(self):
        self.profile={"mode":"local_ollama","endpoint":"http://127.0.0.1:11434",
            "model":"world:latest","model_digest":"a"*64,"embedding_model":"embed:latest",
            "embedding_digest":"b"*64}
        self.world={"packet":{"diagnostic_model_mode":"local_ollama",
            "diagnostic_model_profile":self.profile},"sha256":"old"}
        self.old={"world":self.world,"turns":[{"packet":{"action":{},"boundary":"continue_world"}}]}
        self.base={"fixture":"paired"}
    def test_exact_profile_and_native_factory_forwarded(self):
        from scripts.native_turn import propose_world
        candidate={"packet":{"world":{"sha256":"new"}}}
        with patch("scripts.native_turn.validate_session",return_value=self.old), \
             patch("integrations.concordia_local.installed_profile",return_value=self.profile) as installed, \
             patch("integrations.concordia_local.factories",return_value=(lambda _: "model",lambda _: "embedder")), \
             patch("scripts.native_turn.factory",return_value="native") as factory, \
             patch("integrations.adventure_agenda.stage_next",return_value={"packet":{
                 "kind":"local_initiative","result":{"candidate":candidate}}}) as stage, \
             patch("integrations.adventure_turn_review.stage_world_turn",return_value="review pending") as review:
            self.assertEqual(propose_world(base=self.base,model_name="world",embedding_model="embed"),"review pending")
            self.assertEqual(installed.call_count,2)
            self.assertEqual(stage.call_args.kwargs["local_profile"],self.profile)
            self.assertEqual(stage.call_args.kwargs["factory"](),"native")
            factory.assert_called_once_with([],model="model",embedder="embedder")
            review.assert_called_once_with(candidate["packet"]["world"],base=self.base,scope="synthetic",preparation=None)

    def test_reject_mismatch_player_decision_and_changed_model(self):
        from scripts.native_turn import propose_world
        with patch("scripts.native_turn.validate_session",return_value=self.old), \
             patch("integrations.concordia_local.installed_profile",return_value=self.profile|{"model_digest":"c"*64}), \
             patch("integrations.adventure_agenda.stage_next") as stage:
            with self.assertRaisesRegex(ValueError,"artifacts differ"):
                propose_world(base=self.base,model_name="world",embedding_model="embed")
            stage.assert_not_called()
        self.old["turns"][-1]["packet"]["boundary"]="player_decision"
        with patch("scripts.native_turn.validate_session",return_value=self.old), \
             patch("integrations.concordia_local.installed_profile",return_value=self.profile), \
             patch("integrations.adventure_agenda.stage_next") as stage:
            with self.assertRaisesRegex(ValueError,"player decision"):
                propose_world(base=self.base,model_name="world",embedding_model="embed")
            stage.assert_not_called()
        self.old["turns"][-1]["packet"]["boundary"]="continue_world"
        with patch("scripts.native_turn.validate_session",return_value=self.old), \
             patch("integrations.concordia_local.installed_profile",side_effect=[self.profile,self.profile|{"model_digest":"c"*64}]), \
             patch("integrations.concordia_local.factories",return_value=(None,None)), \
             patch("integrations.adventure_agenda.stage_next",return_value={"packet":{}}), \
             patch("integrations.adventure_turn_review.stage_world_turn") as review:
            with self.assertRaisesRegex(ValueError,"changed during"):
                propose_world(base=self.base,model_name="world",embedding_model="embed")
            review.assert_not_called()
