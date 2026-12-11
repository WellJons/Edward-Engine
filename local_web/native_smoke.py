"""Fixture-only web publication regression using actual native session saves."""
import copy
import json
from pathlib import Path
import tempfile
import uuid
from local_web.store import Store,Conflict
from core.turns import digest
from integrations.adventure_talemate_scene import review_draft
from integrations.adventure_talemate_checkpoint import validate_session

async def verify_two_turn_publication(first_candidate,first_approval,first_pair,candidate,approval,pair,receipt,*,scene_factory):
    first=first_pair["packet"]["turns"][0]
    p=first["packet"]
    draft={"scope":"synthetic","run_id":p["run_id"],"revision":p["revision"],
        "context_hash":first["hash"],"player_action":p["action"]["text"],
        "blocks":[{"id":e["id"],"kind":e["kind"],"text":e["text"],
            "verbatim":e["kind"]=="npc_resolution"} for e in p["consequences"]],
        "status":"needs_review","world_changed":False,"history_committed":False}
    first_receipt=review_draft(first,draft,reviewed_hash=digest(draft),
        evidence="fixture independently reviewed first prose",scope="synthetic")
    def bundle(c,a,p,n):
        t=p["packet"]["turns"][-1]["packet"]
        return {"candidate":c,"approval":a,"pair":p,"narrative":n,
            "reference":{"schema":1,"scope":"fixture","revision":t["revision"],
                "source":"Native fixture, explicitly reviewed","reviewer":"fixture",
                "scene":{"title":"Diagnostic rehearsal","date":None,"place":None,
                    "description":None,"mood":"neutral","present":[]},
                "hero":{"name":t["viewer"],"condition":None,"inventory":None,"abilities":None},
                "people":[],"places":[],"routes":[],"chronology":[]}}
    first_bundle=bundle(first_candidate,first_approval,first_pair,first_receipt)
    second_bundle=bundle(candidate,approval,pair,receipt)
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)/"chat.sqlite3"
        s=Store(path);s.enable_native()
        assert s.native_base() is None
        a=str(uuid.uuid4());s.send("chronicles",a,first_candidate["packet"]["action"])
        try:s.director_reply(a,"Unreviewed text")
        except Conflict:pass
        else:raise AssertionError("Ordinary draft bypassed native mode")
        assert s.native_publish(a,first_bundle)=={"revision":1,"canonical":False}
        assert s.native_publish(a,first_bundle)=={"revision":1,"canonical":False}
        # Actual new process/store connection reads the exact old private pair.
        s=Store(path)
        assert s.native_base()==first_pair
        assert validate_session(s.native_base())["turns"]==[first]
        b=str(uuid.uuid4());s.send("chronicles",b,candidate["packet"]["action"])
        before=s.world_reference()
        try:s.native_publish(b,first_bundle)
        except (ValueError,Conflict):pass
        else:raise AssertionError("Stale native candidate accepted")
        assert s.world_reference()==before and s.native_base()==first_pair
        assert s.page("chronicles")["active"]["request_id"]==b
        bad=copy.deepcopy(second_bundle)
        bad["reference"]["revision"]=99
        try:s.native_publish(b,bad)
        except Conflict:pass
        else:raise AssertionError("Wrong public reference revision accepted")
        assert s.world_reference()==before and s.native_base()==first_pair
        # Force failure after the reply and public reference INSERT, proving
        # both are rolled back if the private save cannot be inserted.
        with s.db() as db:
            db.execute("CREATE TRIGGER reject_native_test BEFORE INSERT ON native_publications BEGIN SELECT RAISE(ABORT,'fixture disk failure'); END")
        import sqlite3
        try:s.native_publish(b,second_bundle)
        except sqlite3.IntegrityError:pass
        else:raise AssertionError("Expected rollback")
        assert s.world_reference()==before and s.native_base()==first_pair
        assert s.page("chronicles")["active"]["request_id"]==b
        with s.db() as db:
            assert db.execute("SELECT COUNT(*) FROM native_archive_turns").fetchone()[0]==1
            db.execute("DROP TRIGGER reject_native_test")
        assert s.native_publish(b,second_bundle)=={"revision":2,"canonical":False}
        assert s.native_base()==pair
        assert s.world_reference()["reference"]["revision"]==2
        public=json.dumps({"history":s.page("chronicles"),"export":s.export("chronicles"),
            "world":s.world_reference(),"status":s.native_status()})
        for marker in ("REMOTE_PRIVATE_SESSION_478","UNREVIEWED_MOVEMENT_478","native_adventure","private_json"):
            assert marker not in public
        assert [r["native_revision"] for r in s.export("chronicles")]==[1,2]
        assert s.page("chronicles")["active"] is None
        from local_web.archive_audit import audit,verified_backup
        report=audit(path)
        assert report["revision"]==2 and report["ready_for_stopped_migration"]
        assert report["capacity"]["remaining_diagnostic_turns"]==254
        backup=Path(folder)/"backup.sqlite3"
        checked=verified_backup(path,backup)
        assert checked["head_pair"]==pair["sha256"]
        assert checked["backup_bytes"]>0 and len(checked["backup_sha256"])==64
        assert Store(backup).native_base()==pair
        assert Store(backup).world_reference()==s.world_reference()
        # Separate Concordia process will exercise the actual web-published
        # native pair. This export contains only synthetic fixture data.
        import os
        continuation_db=os.getenv("EDWARD_CONTINUATION_DB")
        if continuation_db:
            verified_backup(path,Path(continuation_db))

        with Store(backup).db() as db:
            db.execute("UPDATE turns SET reply=? WHERE request_id=?",("Tampered archived reply",a))
        try:audit(backup)
        except ValueError:pass
        else:raise AssertionError("Corrupt archived visible history accepted")
        assert audit(path)==report
        from local_web.archive_audit import compact_backup,export_source
        from local_web.archive_storage import encode,FORMAT
        assert report["storage"]["normalized_publications"]==2
        assert report["storage"]["indexed_turns"]==2
        assert report["storage"]["indexed_events"]==sum(1+len(t["packet"]["consequences"]) for t in pair["packet"]["turns"])
        assert report["storage"]["manifest_bytes"]<report["capacity"]["total_private_bundle_bytes"]
        export=Path(folder)/"source.json"
        entry=first["packet"]["consequences"][0]
        export_source(path,entry["id"],export)
        assert json.loads(export.read_text(encoding="utf-8"))["source"]["entry"]==entry
        # Construct a legacy storage copy using the exact same original
        # native publications. Migration must not modify source or hashes.
        legacy=Path(folder)/"legacy.sqlite3";verified_backup(path,legacy)
        with Store(legacy).db() as db:
            for revision,bundle in enumerate((first_bundle,second_bundle),1):
                db.execute("UPDATE native_publications SET private_json=? WHERE revision=?",(encode(bundle),revision))
            db.execute("DELETE FROM native_archive_events")
            db.execute("DELETE FROM native_archive_turns")
            db.execute("DELETE FROM native_archive_objects")
        legacy_report=audit(legacy)
        assert legacy_report["storage"]["normalized_publications"]==0
        compact=Path(folder)/"compact.sqlite3"
        checked=compact_backup(legacy,compact)
        assert checked["storage"]["normalized_publications"]==2
        assert checked["head_pair"]==pair["sha256"]
        assert Store(compact).native_history()==[first_bundle,second_bundle]
        assert audit(legacy)==legacy_report
        with Store(compact).db() as db:
            db.execute("UPDATE native_archive_events SET actor='Tampered' WHERE entry_id=?",(entry["id"],))
        try:audit(compact)
        except ValueError:pass
        else:raise AssertionError("Corrupt normalized source index accepted")


    verify_quality_publication(first_bundle,second_bundle)
    await verify_quality_queue(first_bundle,scene_factory=scene_factory)
    verify_world_delta(second_bundle,first_pair)


def verify_quality_publication(first_bundle,second_bundle):
    """Actual native saves, strict storage and retained dramatic pressure.

    The semantic judgments are fixtures, not a qualified critic or live canon.
    """
    from local_web.native_quality import build_brief,assess_pending,bound_judgment
    from local_web.jobs import Jobs
    from integrations.adventure_scene_quality import review,prepare,CRITERIA
    from integrations.adventure_narrative_context import export_context
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)/"quality.sqlite3"
        store=Store(path);store.enable_native();store.enable_quality();store.enable_world_review()
        import sys
        from local_web.source_direction import enable,configure_history,history_config,select_history,tick as source_tick,saved
        from local_web import reviewed_summary_catalog as catalog
        enable(store)
        config=history_config(sys.executable,layered=True)
        configure_history(store,config)
        for revision,original in enumerate((first_bundle,second_bundle),1):
            bundle=copy.deepcopy(original)
            request=str(uuid.uuid4())
            store.send("chronicles",request,bundle["candidate"]["packet"]["action"])
            previous=store.native_previous();base=store.native_base()
            context=export_context(bundle["candidate"],bundle["approval"],base=base)
            inputs={"witnesses":[],"motifs":[]}
            if revision==1:inputs.update(previous_pressure="low",recent_modes=[])
            world=bundle["candidate"]["packet"]["world"]
            brief=build_brief(context,world,inputs,previous=previous)
            draft=copy.deepcopy(bundle["narrative"]["packet"]["draft"])
            draft["history_hash"]=digest(context["packet"]["prior"])
            ids=[b["id"] for b in draft["blocks"]]
            def judgment(b,entry):
                p=b["packet"]
                direction={"brief_hash":p["direction"]["hash"],"mode":"investigation",
                    "beats":[{"event_ids":ids,"emphasis":"Observe the actual fixture source."}],
                    "stop_reason":"natural_pause"}
                continuity={"brief_hash":p["continuity"]["hash"],"entry_pressure":entry,
                    "exit_pressure":"high","presence_beats":[],"motif_beats":[],
                    "hook":{"mode":"investigation","event_ids":ids,
                        "stake":"The fixture crossing remains unresolved.",
                        "open_question":"What can the traveler learn next?",
                        "next_pressure":"Only an actual next decision may advance."}}
                evidence={"id":ids[0],"excerpt":draft["blocks"][0]["text"][:1000]}
                assessment={k:{"verdict":"pass","reason":"Fixture-only reviewed source, not a real critic.",
                    "evidence":[evidence]} for k in CRITERIA}
                return {"direction":direction,"continuity":continuity,"assessment":assessment,
                    "witness_performance":[],"reviewer":"fixture: storage qualification only"}
            entry="low" if revision==1 else "high"
            assert brief["packet"]["previous_pressure"]==entry
            if revision==2:assert brief["packet"]["recent_modes"]==["investigation"]
            kw=judgment(brief,entry)
            jobs=Jobs(store)
            assert jobs.begin(request,{"scope":"synthetic","fixture":True})
            jobs.move(request,"proposing","world_review",artifact=bundle["candidate"])
            from local_web.world_review import evidence as world_evidence,validate_report,RULES
            from local_web.world_review_queue import WorldQueue
            from local_web import delegated_world as delegated
            worldq=WorldQueue(store)
            first_profile={"mode":"local_ollama","endpoint":"http://127.0.0.1:11434",
                "model":"fixture-world:latest","model_digest":"a"*64,
                "embedding_model":"fixture-world:latest","embedding_digest":"a"*64}
            second_profile=first_profile|{"model":"fixture-second:latest","model_digest":"b"*64,
                "embedding_model":"fixture-second:latest","embedding_digest":"b"*64}
            material=world_evidence(bundle["candidate"],base)
            selected={e["id"] for e in bundle["approval"]["packet"]["turn"]["packet"]["consequences"]}
            primary_response={"evidence_hash":material["hash"],
                "criteria":{k:{"verdict":"pass","reason":"Fixture reviewed source only.","refs":["coverage"]} for k in RULES},
                "visibility":[{"id":e["entry"]["id"],"hash":e["hash"],"verdict":"visible" if e["entry"]["id"] in selected else "private",
                    "reason":"Fixture exact source perception review.","refs":["journal:"+str(e["entry"]["id"])]} for e in material["packet"]["selectable"]]}
            primary=validate_report(material,primary_response)
            assert worldq.begin(request,bundle["candidate"]["sha256"],first_profile)
            worldq.finish(request,bundle["candidate"]["sha256"],"passed",primary)
            def no_world_inference():raise AssertionError("Unexpected second world inference")
            if revision==1:
                assert delegated.tick(store,second_profile,model_factory=no_world_inference)=="coverage_review_required"
                jobs.approve(request,bundle["approval"])
            else:
                try:full=delegated.material(bundle["candidate"],base)
                except delegated.CoverageRequired:
                    # An oversized original-native fixture must not be silently truncated.
                    assert delegated.tick(store,second_profile,model_factory=no_world_inference)=="coverage_review_required"
                    jobs.approve(request,bundle["approval"])
                else:
                    class SecondWorld:
                        def sample_text(self,prompt,**kwargs):
                            assert full["hash"] in prompt
                            return json.dumps({"material_hash":full["hash"],
                                "criteria":{k:{"verdict":"pass","reason":"Fixture reviewed exact rule."} for k in RULES},
                                "changes":[{"index":i,"verdict":"pass","reason":"Fixture reviewed native changed value."} for i in range(len(full["packet"]["changes"]))],
                                "visibility":[{"id":e["entry"]["id"],"hash":e["hash"],
                                    "verdict":"visible" if e["entry"]["id"] in selected else "private",
                                    "reason":"Fixture reviewed exact perception."} for e in full["packet"]["selectable"]],
                                "boundary":None})
                    assert delegated.tick(store,second_profile,model_factory=SecondWorld)=="passed"
                    assert store.native_base()==base
                    store=Store(path);jobs=Jobs(store)
                    assert delegated.tick(store,second_profile,model_factory=no_world_inference)=="approved"
                    bundle["approval"]=jobs.current()["approval"]
                    assert bundle["approval"]["packet"]["turn"]==original["approval"]["packet"]["turn"]
                    assert bundle["approval"]["packet"]["evidence"].startswith(delegated.PREFIX)
            source_plan={"context_hash":context["hash"],"mode":"investigation",
                "beats":[{"id":e["id"],"emphasis":"neutral"} for e in context["packet"]["turn"]["packet"]["consequences"]]}
            class SourcePlanner:
                def sample_text(self,prompt,**kwargs):return json.dumps(source_plan)
            # Make subprocess errors diagnosable for synthetic CI data only.
            import subprocess
            from unittest.mock import patch as fixture_patch
            original_run=subprocess.run
            def fixture_run(*args,**kwargs):
                kwargs["stderr"]=subprocess.PIPE
                try:return original_run(*args,**kwargs)
                except subprocess.CalledProcessError as exc:
                    raise AssertionError("Synthetic Talemate worker error: "+exc.stderr.decode("utf-8",errors="replace")[-5000:]) from exc
            with fixture_patch("subprocess.run",side_effect=fixture_run):
                selection=select_history(context,config,summaries=catalog.for_context(store,context))
            from local_web.source_direction import propose as source_propose
            assert source_propose(context,model=SourcePlanner(),history=selection)["history"]==selection
            def selector(ctx):
                assert ctx==context
                return selection
            assert source_tick(store,{"fixture":"summary"},model_factory=SourcePlanner,history_selector=selector)=="ready"
            assert saved(store,request,context)["history"]["packet"]["method"]=="talemate-layered-v1"
            jobs.move(request,"approved","drafting")
            jobs.move(request,"drafting","narrative_review",artifact=draft)
            submission={"brief_hash":brief["hash"],"draft_hash":digest(draft),"judgment":kw}
            assert bound_judgment(jobs.current(),brief,submission)==kw
            try:bound_judgment(jobs.current(),brief,submission|{"draft_hash":"changed"})
            except ValueError:pass
            else:raise AssertionError("Stale prose judgment accepted")
            bad=copy.deepcopy(kw);bad["assessment"]["causality"]["verdict"]="fail"
            class Critic:
                def sample_text(self,prompt,**kwargs):
                    assert "REMOTE_PRIVATE_SESSION_478" not in prompt
                    assert "native_adventure" not in prompt
                    return json.dumps({"brief_hash":brief["hash"],"draft_hash":digest(draft),
                        "assessment":bad["assessment"],"witness_performance":[]})
            report=assess_pending(store,request,inputs,
                {"direction":kw["direction"],"continuity":kw["continuity"]},model=Critic())
            assert report["proposal"]["packet"]["status"]=="model_rejected"
            assert report["proposal"]["packet"]["publication_allowed"] is False
            assert store.native_base()==base and jobs.current()["stage"]=="narrative_review"
            assert review(context,brief,draft,**bad)["status"]=="rejected"
            receipt=review(context,brief,draft,**kw)
            bundle["narrative"]=receipt["packet"]["native_review"]
            bundle["quality"]={"brief":brief,"receipt":receipt}
            try:store.native_publish(request,original)
            except Conflict:pass
            else:raise AssertionError("Strict quality mode accepted legacy publication")
            if revision==2:
                reset=prepare(context,witnesses=[],motifs=[],previous_pressure="low",recent_modes=[],
                    turning_points=brief["packet"]["turning_points"])
                wrong=review(context,reset,draft,**judgment(reset,"low"))
                changed=copy.deepcopy(bundle)
                changed["quality"]={"brief":reset,"receipt":wrong}
                changed["narrative"]=wrong["packet"]["native_review"]
                try:store.native_publish(request,changed)
                except ValueError:pass
                else:raise AssertionError("Prior emotional pressure was reset")
            assert store.native_base()==base
            assert store.native_publish(request,bundle)=={"revision":revision,"canonical":False}
            store=Store(path)
            assert store.native_previous()["quality"]==bundle["quality"]
            assert store.quality_required()
            assert store.native_publish(request,bundle)=={"revision":revision,"canonical":False}
            public=json.dumps({"status":store.native_status(),"history":store.export("chronicles")})
            assert "witness_performance" not in public and "fixture: storage qualification" not in public
        # The actual original pair remains untouched while a new reviewed
        # summary is stored, restored and sent through the native worker.
        prior_head=store.native_base()
        package=catalog.export(store,1,1)
        kw={"text":"The traveler inspected the ferry gate.","reviewer":"fixture director",
            "reason":"Fixture review of exact first native source.","attest":True}
        try:catalog.accept(store,package,**(kw|{"attest":False}))
        except ValueError:pass
        else:raise AssertionError("Summary accepted without attestation")
        accepted=catalog.accept(store,package,**kw)
        store=Store(path)
        assert store.native_base()==prior_head
        assert catalog.for_context(store,context)==[accepted]
        try:catalog.accept(store,package,**kw)
        except Conflict:pass
        else:raise AssertionError("Stale summary package accepted")
        receipt=select_history(context,config,summaries=catalog.for_context(store,context))
        assert receipt["packet"]["summary_catalog"]==[accepted]
        assert receipt["packet"]["method"]=="talemate-layered-v1"
        from local_web.archive_audit import audit
        result=audit(path)
        assert result["revision"]==2 and result["quality_required"]
        assert result["storage"]["indexed_quality_receipts"]==2
        from unittest.mock import patch
        from local_web.archive_audit import compact_backup
        history=store.native_history()
        turns=history[-1]["pair"]["packet"]["turns"]
        head=history[-1]["pair"]["sha256"]
        expected=[{"turn_hash":t["hash"],"quality":b["quality"]} for t,b in zip(turns,history)]
        # Old world/object restoration must not be used by the indexed reader.
        with patch("local_web.archive_storage.unpack",side_effect=AssertionError("Old world unpacked")), \
             patch("integrations.adventure_talemate_checkpoint.validate_session",side_effect=AssertionError("Old world validated")):
            assert list(store.iter_native_quality(prior=turns,expected_head=head))==expected
        try:list(store.iter_native_quality(prior=turns,expected_head="stale"))
        except ValueError:pass
        else:raise AssertionError("Stale receipt index head accepted")
        # Incomplete old index falls back to the exact original native bundle.
        with store.db() as db:db.execute("DELETE FROM native_archive_quality WHERE revision=1")
        assert list(store.iter_native_quality(prior=turns,expected_head=head))==expected
        backup=Path(folder)/"quality-compact.sqlite3"
        checked=compact_backup(path,backup)
        assert checked["storage"]["indexed_quality_receipts"]==2
        assert audit(path)["storage"]["indexed_quality_receipts"]==1
        restored=Store(backup)
        assert list(restored.iter_native_quality(prior=turns,expected_head=head))==expected
        # A corrupt existing receipt must not silently fall back.
        with restored.db() as db:db.execute("UPDATE native_archive_quality SET proof_hash='changed' WHERE revision=2")
        try:list(restored.iter_native_quality(prior=turns,expected_head=head))
        except ValueError:pass
        else:raise AssertionError("Corrupt receipt accepted")
        try:audit(backup)
        except ValueError:pass
        else:raise AssertionError("Corrupt quality index accepted by full audit")



async def verify_quality_queue(original,*,scene_factory):
    """Real native source + fixture critic + actual filesystem repair bridge."""
    import time
    from local_web.jobs import Jobs
    from local_web.world_review import evidence as world_evidence,validate_report,RULES
    from local_web.world_review_queue import WorldQueue,tick as world_tick
    from local_web.review_console import snapshot as review_snapshot,verify_export
    from local_web.native_quality import build_brief
    from local_web.quality_queue import QualityQueue
    from local_web.quality_worker import tick
    from local_web.native_planner import snapshot,accept
    from local_web.planner_queue import tick as planner_tick,PlannerQueue
    from local_web.source_direction import enable as enable_direction,saved as saved_direction,validate as validate_direction
    from local_web.native_worker import step as native_step
    from integrations.adventure_scene_quality import review,CRITERIA
    from integrations.adventure_narrative_context import export_context
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder);path=root/"quality-queue.sqlite3";bridge=root/"bridge";bridge.mkdir()
        (bridge/"ready.json").write_text(json.dumps({"status":"ready","time":time.time()}),encoding="utf-8")
        store=Store(path);store.enable_native();store.enable_quality();store.enable_world_review();enable_direction(store)
        import sys
        from local_web.source_direction import configure_history,history_config,select_history
        native_config=history_config(sys.executable)
        configure_history(store,native_config)
        bundle=copy.deepcopy(original)
        req=str(uuid.uuid4());store.send("chronicles",req,bundle["candidate"]["packet"]["action"])
        jobs=Jobs(store);jobs.begin(req,{"narrator":"astra","bridge":str(bridge)})
        jobs.move(req,"proposing","world_review",artifact=bundle["candidate"])
        try:jobs.approve(req,bundle["approval"])
        except Conflict:pass
        else:raise AssertionError("World gate bypassed before critic")
        material=world_evidence(bundle["candidate"],None)
        assert material["packet"]["baseline_known"] is False
        selected={x["id"] for x in bundle["approval"]["packet"]["turn"]["packet"]["consequences"]}
        response={"evidence_hash":material["hash"],
            "criteria":{k:{"verdict":"pass","reason":"Fixture advisory judgment of projected evidence.","refs":["coverage"]} for k in RULES},
            "visibility":[{"id":x["entry"]["id"],"hash":x["hash"],
                "verdict":"visible" if x["entry"]["id"] in selected else "private",
                "reason":"Fixture visibility selection from trusted original review.",
                "refs":["journal:"+str(x["entry"]["id"])]} for x in material["packet"]["selectable"]]}
        uncertain=copy.deepcopy(response);uncertain["criteria"]["knowledge"]["verdict"]="uncertain"
        assert validate_report(material,uncertain)["packet"]["status"]=="world_rejected"
        omitted=copy.deepcopy(response);omitted["visibility"].pop()
        try:validate_report(material,omitted)
        except ValueError:pass
        else:raise AssertionError("Incomplete visibility accepted")
        class WorldCritic:
            def sample_text(self,prompt,**kwargs):return json.dumps(response)
        world_profile={"fixture":"world"}
        assert world_tick(store,world_profile,model_factory=WorldCritic)=="passed"
        store=Store(path);jobs=Jobs(store)
        def no_world_model():raise AssertionError("World critic regenerated result after restart")
        assert world_tick(store,world_profile,model_factory=no_world_model)=="passed"
        assert jobs.current()["stage"]=="world_review"
        assert not list(bridge.glob("inbox/*.json"))
        package=review_snapshot(store,req)
        assert package["packet"]["gate"]=="world" and package["packet"]["candidate"]==bundle["candidate"]
        assert verify_export(store,package)==package["packet"]
        assert WorldQueue(store).accept(req,evidence_text=bundle["approval"]["packet"]["evidence"],
            expected_candidate=package["packet"]["candidate"]["sha256"],expected_report=package["packet"]["report"]["hash"])==bundle["approval"]
        try:verify_export(store,package)
        except Conflict:pass
        else:raise AssertionError("Previous world review package remains acceptable")
        ctx=export_context(bundle["candidate"],bundle["approval"],base=None)
        config={"narrator":"astra","bridge":str(bridge)}
        try:jobs.move(req,"approved","drafting")
        except Conflict:pass
        else:raise AssertionError("Pre-narration direction bypassed")
        assert native_step(store,config)=="approved"
        assert not list(bridge.glob("inbox/*.json"))
        source_plan={"context_hash":ctx["hash"],"mode":"investigation",
            "beats":[{"id":e["id"],"emphasis":"sensory"} for e in ctx["packet"]["turn"]["packet"]["consequences"]]}
        class SourcePlanner:
            def sample_text(self,prompt,**kwargs):
                assert "REMOTE_PRIVATE_SESSION_478" not in prompt
                assert "native_adventure" not in prompt
                return json.dumps(source_plan)
        planner_profile={"fixture":"planner"}
        history_calls=[]
        def native_selector(context):
            history_calls.append(context["hash"])
            receipt=select_history(context,native_config)
            assert receipt["packet"]["total_sources"]==0 and receipt["packet"]["recent"]==[]
            return receipt
        assert planner_tick(store,planner_profile,model_factory=SourcePlanner)=="source_configuration_mismatch"
        assert planner_tick(store,planner_profile,model_factory=SourcePlanner,history_selector=native_selector)=="source_ready"
        store=Store(path);jobs=Jobs(store)
        configure_history(store,native_config)
        try:configure_history(store,None)
        except Conflict:pass
        else:raise AssertionError("Native history silently disabled")
        assert planner_tick(store,planner_profile,model_factory=no_world_model,history_selector=no_world_model)=="source_ready"
        actual_plan=saved_direction(store,req,ctx)
        assert actual_plan|{"history":None}==source_plan|{"history":None}
        assert actual_plan["history"]["packet"]["total_sources"]==0
        assert history_calls==[ctx["hash"]]
        bad=copy.deepcopy(source_plan);bad["beats"][0]["emphasis"]="Invent new event."
        try:validate_direction(ctx,bad)
        except ValueError:pass
        else:raise AssertionError("Unsafe free-text direction accepted")
        (bridge/"ready.json").write_text(json.dumps({"status":"ready","time":time.time()}),encoding="utf-8")
        assert native_step(store,config)=="drafting"
        initial=next((bridge/"inbox").glob("*.json"))
        message=json.loads(initial.read_bytes())
        assert "Редакторские акценты" in message["prompt"]
        assert "prior_visible_notice" in message["prompt"]
        assert "REMOTE_PRIVATE_SESSION_478" not in message["prompt"]
        assert "native_adventure" not in message["prompt"]
        inputs={"witnesses":[],"motifs":[],"previous_pressure":None,"recent_modes":[]}
        brief=build_brief(ctx,bundle["candidate"]["packet"]["world"],inputs,previous=None)
        draft=copy.deepcopy(bundle["narrative"]["packet"]["draft"])
        draft["history_hash"]=digest(ctx["packet"]["prior"])
        initial.rename(bridge/"processing"/initial.name)
        (bridge/"outbox"/initial.name).write_text(json.dumps({"id":message["id"],"status":"success",
            "text":json.dumps({"blocks":[{"id":b["id"],"text":b["text"]} for b in draft["blocks"] if not b["verbatim"]]})}),encoding="utf-8")
        assert native_step(store,config)=="narrative_review"
        assert jobs.current()["draft"]==draft
        ids=[b["id"] for b in draft["blocks"]]
        b=brief["packet"]
        plan={"direction":{"brief_hash":b["direction"]["hash"],"mode":"investigation",
                "beats":[{"event_ids":ids,"emphasis":"Observe actual source."}],"stop_reason":"natural_pause"},
              "continuity":{"brief_hash":b["continuity"]["hash"],"entry_pressure":"low","exit_pressure":"low",
                "presence_beats":[],"motif_beats":[],"hook":{"mode":"investigation","event_ids":ids,
                "stake":"The crossing remains unresolved.","open_question":"What can the traveler learn?",
                "next_pressure":"Wait for a meaningful next decision."}}}
        profile={"mode":"local_ollama","endpoint":"http://127.0.0.1:11434","model":"fixture-critic:latest",
            "model_digest":"a"*64,"embedding_model":"fixture-critic:latest","embedding_digest":"a"*64};calls=[]
        class Critic:
            def sample_text(self,prompt,**kwargs):
                current=Jobs(store).current()["draft"]
                ref={"id":ids[0],"excerpt":current["blocks"][0]["text"][:1000]}
                assessment={k:{"verdict":"pass","reason":"Fixture judgment only; not a qualified critic.",
                    "evidence":[ref]} for k in CRITERIA}
                if not calls:
                    assessment["immersion"]["verdict"]="fail"
                    assessment["immersion"]["reason"]="PRIVATE_CRITIC_REASON not for external narrator."
                calls.append(prompt)
                return json.dumps({"brief_hash":brief["hash"],"draft_hash":digest(current),
                    "assessment":assessment,"witness_performance":[]})
        evidence=snapshot(store,req)[-1]
        assert evidence["packet"]["witnesses"]==[]
        assert "REMOTE_PRIVATE_SESSION_478" not in json.dumps(evidence)
        class Planner:
            def sample_text(self,prompt,**kwargs):
                if "REVIEW PROPOSAL" in prompt:
                    return json.dumps({"evidence_hash":evidence["hash"],"witnesses":[],"motifs":[]})
                return json.dumps({"brief_hash":brief["hash"],"draft_hash":digest(draft),**plan})
        planner_profile={"fixture":"planner"}
        assert planner_tick(store,planner_profile,model_factory=Planner)=="ready"
        store=Store(path);jobs=Jobs(store)
        def no_model():raise AssertionError("Saved planner proposal was regenerated")
        assert planner_tick(store,planner_profile,model_factory=no_model)=="ready"
        proposal=PlannerQueue(store).current()["proposal"]
        assert proposal["packet"]["publication_allowed"] is False
        assert store.native_status()["planner_job"]=={"stage":"ready"}
        stale=copy.deepcopy(proposal);stale["packet"]["draft_hash"]="changed";stale["hash"]=digest(stale["packet"])
        try:accept(store,req,stale,profile=profile)
        except Conflict:pass
        else:raise AssertionError("Stale planner proposal accepted")
        queue=QualityQueue(store)
        assert queue.current() is None
        package=review_snapshot(store,req)
        assert package["packet"]["gate"]=="plan" and package["packet"]["proposal"]==proposal
        assert verify_export(store,package)==package["packet"]
        # Resume the saved validated plan via the opt-in launch path, not
        # another model call or trusted world/narrative approval.
        assert planner_tick(store,planner_profile,model_factory=no_model,auto_plan_profile=profile)=="critic_queued"
        assert planner_tick(store,planner_profile,model_factory=no_model,auto_plan_profile=profile)=="critic_active"
        assert store.native_base() is None and jobs.current()["stage"]=="narrative_review"
        try:verify_export(store,package)
        except Conflict:pass
        else:raise AssertionError("Already accepted planner export remains acceptable")
        assert queue.enqueue(req,inputs,plan,profile)==1
        assert tick(store,{"fixture":"different"},model_factory=Critic)=="configuration_mismatch"
        assert not calls
        assert tick(store,profile,model_factory=Critic,auto_repair=True)=="rejected"
        assert store.native_base() is None
        report=queue.current()["report"]
        assert report["proposal"]["packet"]["failed"]==["immersion"]
        assert report["proposal"]["packet"]["publication_allowed"] is False
        # Even a local publication call cannot bypass an outstanding rejection.
        try:store.native_publish(req,bundle)
        except Conflict:pass
        else:raise AssertionError("Rejected draft published")
        assert tick(store,profile,model_factory=Critic,auto_repair=True)=="repair_pending"
        assert tick(store,profile,model_factory=Critic,auto_repair=True)=="repair_pending"
        request=next((bridge/"inbox").glob("*.json"));raw=request.read_bytes()
        q=json.loads(raw);assert "PRIVATE_CRITIC_REASON" not in q["prompt"]
        assert "Редакторские акценты" in q["prompt"]
        assert "REMOTE_PRIVATE_SESSION_478" not in q["prompt"]
        assert "native_adventure" not in q["prompt"]
        store=Store(path);jobs=Jobs(store);queue=QualityQueue(store)
        assert tick(store,profile,model_factory=Critic,auto_repair=True)=="repair_pending"
        assert request.read_bytes()==raw and len(list((bridge/"inbox").glob("*.json")))==1
        editable=[x for x in draft["blocks"] if not x["verbatim"]]
        assert editable
        response={"id":q["id"],"status":"success","text":json.dumps({"blocks":[
            {"id":x["id"],"text":"Fixture restatement: "+x["text"]} for x in editable]})}
        request.rename(bridge/"processing"/request.name)
        (bridge/"outbox"/request.name).write_text(json.dumps(response),encoding="utf-8")
        assert tick(store,profile,model_factory=Critic,auto_repair=True)=="repaired"
        fixed=jobs.current()["draft"]
        assert fixed!=draft and jobs.current()["candidate"]==bundle["candidate"]
        assert jobs.current()["approval"]==bundle["approval"]
        assert queue.current()["original_draft"]==draft
        assert queue.current()["repaired_draft"]==fixed
        assert store.native_base() is None
        assert tick(store,profile,model_factory=Critic,auto_repair=True)=="queued"
        assert queue.current()["attempt"]==2
        assert tick(store,profile,model_factory=Critic,auto_repair=True)=="passed"
        assert len(calls)==2 and store.native_base() is None
        public=json.dumps(store.native_status())
        assert "PRIVATE_CRITIC_REASON" not in public and "original_draft" not in public
        package=review_snapshot(store,req)
        assert package["packet"]["gate"]=="narrative" and package["packet"]["draft"]==fixed
        assert verify_export(store,package)==package["packet"]
        tampered=copy.deepcopy(package);tampered["packet"]["draft"]["blocks"][0]["text"]="Changed"
        tampered["hash"]=digest(tampered["packet"])
        try:verify_export(store,tampered)
        except Conflict:pass
        else:raise AssertionError("Re-sealed changed review export accepted")
        r=queue.current()["report"]["proposal"]["packet"]
        judgment=plan|{"assessment":r["assessment"],"witness_performance":r["witness_performance"],
                       "reviewer":"fixture trusted approval, not real model qualification"}
        receipt=review(ctx,brief,fixed,**judgment)
        bundle["narrative"]=receipt["packet"]["native_review"]
        bundle["quality"]={"brief":brief,"receipt":receipt}
        changed=copy.deepcopy(bundle);changed["quality"]["receipt"]["packet"]["direction"]["stop_reason"]="player_decision"
        try:store.native_publish(req,changed)
        except Conflict:pass
        else:raise AssertionError("Changed critic plan published")
        # Actual paired archive publication via explicit second-critic delegation.
        # Both verdicts and model fingerprints are fixtures, not real inference.
        from local_web.delegated_review import tick as final_tick
        from integrations.adventure_scene_quality import propose_model_assessment
        final_profile=profile|{"model":"fixture-final:latest","embedding_model":"fixture-final:latest",
            "model_digest":"b"*64,"embedding_digest":"b"*64}
        assessments=[]
        def final_assess(material,selected):
            assert selected==final_profile
            assert set(material)=={"context","brief","draft","plan"}
            assert "PRIVATE_CRITIC_REASON" not in json.dumps(material)
            assessments.append(True)
            return propose_model_assessment(material["context"],material["brief"],material["draft"],
                model=Critic(),scope="synthetic",**material["plan"])
        def never_assess(*_):raise AssertionError("Repeated independent inference")
        async def run_final(st,selected,assessor):
            return await final_tick(st,selected,assess=assessor,scene_factory=scene_factory)
        assert await run_final(store,profile,never_assess)=="distinct_model_required"
        assert await run_final(store,final_profile,final_assess)=="passed"
        assert len(assessments)==1 and store.native_base() is None
        assert store.native_status()["delegated_review_job"]=={"stage":"passed"}
        # A new DB connection resumes exact publication without another
        # model call. Native archive construction is the real Talemate path.
        store=Store(path)
        assert await run_final(store,final_profile,never_assess)=="published"
        assert await run_final(store,final_profile,never_assess)=="idle"
        assert store.native_status()["quality_job"] is None
        assert store.native_status()["delegated_review_job"] is None
        assert QualityQueue(store).current() is None
        published=store.native_previous()
        assert published["quality"]["receipt"]["packet"]["reviewer"].startswith("Delegated synthetic second-critic review ")
        assert published["candidate"]==bundle["candidate"] and published["approval"]==bundle["approval"]
        from local_web.archive_audit import audit,verified_backup
        assert audit(path)["revision"]==1
        backup=Path(folder)/"delegated-backup.sqlite3"
        verified_backup(path,backup)
        with Store(backup).db() as db:
            db.execute("DELETE FROM native_delegated_reviews")
        try:audit(backup)
        except Conflict:pass
        else:raise AssertionError("Delegated publication accepted without independent proof")


def verify_world_delta(bundle,base):
    from local_web.world_review import evidence
    material=evidence(bundle["candidate"],base)["packet"]
    assert material["baseline_known"] is True
    assert material["minute_before"]<=material["minute_after"]
    assert [e["text"] for e in material["journal"] if e["kind"]=="player_action"]==[bundle["candidate"]["packet"]["action"]]
    assert material["requires_full_trusted_review"]
    assert "native_adventure" not in material["sections"]
    assert all(v["baseline_known"] for v in material["sections"].values())


async def verify_worker_pipeline(scene_factory,concordia_python):
    """Actual child-process proposal -> durable gates -> original native archive."""
    from local_web.native_worker import step,policy
    from local_web.jobs import Jobs
    from integrations.adventure_turn_review import approve
    from local_web.native_review import apply_prequalified_world,source_receipt,advance,SemanticReviewRequired
    from scripts.native_session_rehearsal import FIRST,SECOND
    import time
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder);path=root/"chat.sqlite3";bridge=root/"bridge";bridge.mkdir()
        (bridge/"ready.json").write_text(json.dumps({"status":"ready","time":time.time()}),encoding="utf-8")
        store=Store(path);store.enable_native()
        config=policy(python=concordia_python,bridge=bridge)
        for revision,action in enumerate((FIRST,SECOND),1):
            req=str(uuid.uuid4());store.send("chronicles",req,action)
            base=store.native_base()
            assert step(store,config)=="world_review"
            # Load the persisted candidate from a new DB connection.
            store=Store(path);jobs=Jobs(store);job=jobs.current()
            candidate=job["candidate"];p=candidate["packet"]
            assert p["action"]==action and p["revision"]==revision
            selected={e["entry"]["id"]:e["hash"] for e in p["entries"] if e["entry"]["kind"]=="scene_resolution"}
            assert selected
            approval=approve(candidate,base=base,reviewed_hashes=selected,
                world_hash=p["world"]["sha256"],evidence="fixture independently reviewed scene",scope="synthetic")
            bad=copy.deepcopy(candidate);bad["packet"]["action"]="Different human action"
            try:apply_prequalified_world(store,req,candidate=bad,approval=approval)
            except Conflict:pass
            else:raise AssertionError("Mismatched prequalified world accepted")
            assert jobs.current()["stage"]=="world_review"
            apply_prequalified_world(store,req,candidate=candidate,approval=approval)
            # Original filesystem bridge receives ONLY reviewed visible
            # text. CI supplies a fixture response, not real Astra.
            (bridge/"ready.json").write_text(json.dumps({"status":"ready","time":time.time()}),encoding="utf-8")
            assert step(store,config)=="drafting"
            pending=list((bridge/"inbox").glob("*.json"))
            assert len(pending)==1
            q=json.loads(pending[0].read_text(encoding="utf-8"))
            assert "REMOTE_PRIVATE_SESSION_478" not in q["prompt"]
            assert "native_adventure" not in q["prompt"]
            raw=pending[0].read_bytes()
            # Resume the same external request without duplication.
            store=Store(path)
            assert step(store,config)=="drafting"
            assert pending[0].read_bytes()==raw
            turn=approval["packet"]["turn"]
            visible=[e for e in turn["packet"]["consequences"] if e["kind"]!="npc_resolution"]
            response={"id":q["id"],"status":"success","text":json.dumps({"blocks":[{"id":e["id"],"text":e["text"]} for e in visible]})}
            pending[0].rename(bridge/"processing"/pending[0].name)
            (bridge/"outbox"/pending[0].name).write_text(json.dumps(response),encoding="utf-8")
            assert step(store,config)=="narrative_review"
            job=Jobs(store).current()
            for mutation in ("text","history_hash","player_action"):
                changed=copy.deepcopy(job)
                if mutation=="text":changed["draft"]["blocks"][0]["text"]+=" Invented event."
                else:changed["draft"][mutation]="changed"
                try:source_receipt(changed,base)
                except SemanticReviewRequired:pass
                else:raise AssertionError("Changed narrative bypassed exact-source gate")
            assert store.native_base()==base
            # Prove the reviewer never archives a differing draft.
            with store.db() as db:
                changed=copy.deepcopy(job["draft"])
                changed["blocks"][0]["text"]+=" Invented event."
                db.execute("UPDATE native_jobs SET draft=? WHERE request_id=?",(json.dumps(changed),req))
            def forbidden_scene():
                raise AssertionError("Unreviewed narrative reached native archive")
            assert await advance(store,scene_factory=forbidden_scene)=="semantic_review_required"
            assert store.native_base()==base and store.native_status()["revision"]==revision-1
            with store.db() as db:
                db.execute("UPDATE native_jobs SET draft=? WHERE request_id=?",(json.dumps(job["draft"]),req))
            # The exact-source reviewer reconstructs the original Talemate
            # archive and publishes the paired checkpoint without manual prose review.
            assert await advance(store,scene_factory=scene_factory)=="published"
            assert store.native_status()["job"] is None
            pair=store.native_base()
            assert validate_session(pair)["turns"][-1]==turn
            assert store.native_status()["revision"]==revision
            assert await advance(store,scene_factory=forbidden_scene)=="idle"
            assert step(store,config)=="idle"
        assert [x["native_revision"] for x in store.export("chronicles")]==[1,2]


def verify_segment_publication(first_candidate,first_approval,first_pair,candidate,approval,pair):
    """SQLite transaction and backup of an actual native scene rollover."""
    from local_web.native_review import fixture_reference
    from local_web.archive_audit import audit,verified_backup
    from integrations.adventure_narrative_context import export_context
    from integrations.adventure_checkpoint import _digest
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder);path=root/"chat.sqlite3";store=Store(path);store.enable_native()
        original=None
        for c,a,p in ((first_candidate,first_approval,first_pair),(candidate,approval,pair)):
            base=store.native_base();ctx=export_context(c,a,base=base)["packet"]
            t=ctx["turn"];tp=t["packet"]
            draft={"scope":"synthetic","run_id":tp["run_id"],"revision":tp["revision"],
                "context_hash":t["hash"],"player_action":tp["action"]["text"],
                "history_hash":digest(ctx["prior"]),"blocks":[{"id":e["id"],"kind":e["kind"],
                    "text":e["text"],"verbatim":e["kind"]=="npc_resolution"} for e in tp["consequences"]],
                "status":"needs_review","world_changed":False,"history_committed":False}
            receipt=review_draft(t,draft,reviewed_hash=digest(draft),evidence="Fixture-only source review",scope="synthetic")
            bundle={"candidate":c,"approval":a,"pair":p,"narrative":receipt,"reference":fixture_reference(t)}
            req=str(uuid.uuid4());store.send("chronicles",req,tp["action"]["text"])
            if base is not None:
                changed=copy.deepcopy(bundle)
                changed["pair"]["packet"]["segment"]["previous_pair"]="f"*64
                changed["pair"]["sha256"]=_digest(changed["pair"]["packet"])
                try:store.native_publish(req,changed)
                except (ValueError,Conflict):pass
                else:raise AssertionError("Wrong segment predecessor published")
                assert store.native_base()==base
            assert store.native_publish(req,bundle)["revision"]==tp["revision"]
            assert store.native_publish(req,bundle)["revision"]==tp["revision"]
            store=Store(path)
            if original is None:original=store.native_previous()
        assert store.native_history()[0]==original
        assert store.native_base()==pair
        assert [x["native_revision"] for x in store.export("chronicles")]==[1,2]
        checked=audit(path)
        assert checked["revision"]==2
        backup=root/"segmented.sqlite3"
        assert verified_backup(path,backup)["head_pair"]==pair["sha256"]
        assert Store(backup).native_history()==store.native_history()
