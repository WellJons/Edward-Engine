"""Original Talemate archive of actual Concordia autonomous steps.

Input originates from the independent web continuation CI, never generated
from hypothetical NPC prose. Resume a genuine next human turn separately.
"""
import copy
import json
import os
from pathlib import Path
import pytest
from core.turns import digest
from integrations.adventure_talemate_checkpoint import (
    validate_session,validate_segment_extension,restore_native_session)
from integrations.adventure_turn_review import archive_autonomous,autonomous_source
from integrations.adventure_talemate_scene import source_entries,review_draft,approved_readout
from integrations.adventure_narrative_context import checked_context
from integrations.adventure_history_selection import select,material
from local_web.astra_narrator import _plan
from local_web.archive_storage import DDL,index_turn,audit_index,source
from local_web.native_continuation import checked

@pytest.mark.asyncio
async def test_mixed_native_archive_and_player_boundary(persistence_scene_factory,tmp_path):
    pair=json.loads(Path(os.environ["EDWARD_SESSION_OUTPUT"]).read_text(encoding="utf-8"))
    session=json.loads(Path(os.environ["EDWARD_CONTINUATION_OUT"]).read_text(encoding="utf-8"))
    original=copy.deepcopy(pair)
    data=validate_session(pair)
    assert checked(session)["head"]["pair"]==pair["sha256"]
    chain=session["packet"]["chain"]
    assert len(chain)==2
    for i,record in enumerate(chain):
        candidate,approval=record["candidate"],record["approval"]
        turn=autonomous_source(candidate,approval,base=pair,scope="synthetic")
        old=validate_session(pair)["turns"]
        scene=persistence_scene_factory()
        await restore_native_session(pair,scene=scene,scope="synthetic")
        previous_ids=[m.id for m in scene.history]
        new=archive_autonomous(scene,candidate,approval,base=pair,scope="synthetic")
        validated=validate_segment_extension(new,pair)
        assert validated["turns"]==[*old,turn]
        t=turn["packet"]
        assert t["action"] is None and t["revision"]==len(old)+1
        assert t["boundary"]==("continue_world" if i==0 else "player_decision")
        assert [m.id for m in scene.history][:len(previous_ids)]==previous_ids
        assert all(e["kind"]!="player_action" for e in source_entries(t))
        ctx_packet={"scope":"synthetic","turn":turn,"prior":old}
        ctx={"packet":ctx_packet,"hash":digest(ctx_packet)}
        checked_context(ctx)
        _,current,rewrite,prompt=_plan(ctx,style_version=2)
        assert '"chosen_action":null' in prompt
        assert "REMOTE_PRIVATE_SESSION_478" not in prompt
        draft={"scope":"synthetic","run_id":t["run_id"],"revision":t["revision"],
               "context_hash":turn["hash"],"player_action":None,
               "history_hash":digest(old),"blocks":[e|{"verbatim":e["kind"]=="npc_resolution"} for e in current],
               "status":"needs_review","world_changed":False,"history_committed":False}
        receipt=review_draft(turn,draft,reviewed_hash=digest(draft),
            evidence="Fixture exact native source, no semantic model claim.",scope="synthetic")
        assert approved_readout(new,receipt)["player_action"] is None
        bad=draft|{"player_action":"Wait."}
        with pytest.raises(ValueError):review_draft(turn,bad,reviewed_hash=digest(bad),
            evidence="Fixture rejection of fabricated human action.",scope="synthetic")
        detached=persistence_scene_factory();detached.character_data={}
        selected=await select(ctx,scene=detached,workspace=tmp_path)
        assert material(ctx,selected)["total_sources"]==sum(len(source_entries(x["packet"])) for x in old)
        pair=new
        if i==0 and "EDWARD_DEVELOPMENT_PAIR" in os.environ:
            Path(os.environ["EDWARD_DEVELOPMENT_PAIR"]).write_text(json.dumps(pair,ensure_ascii=False),encoding="utf-8")
    final=validate_session(pair)
    assert len(final["turns"])==4
    assert sum(t["packet"]["action"] is not None for t in final["turns"])==2
    assert final["turns"][:2]==original["packet"]["turns"]
    # Preserve exact normalized source identities; never index a null action.
    import sqlite3
    with sqlite3.connect(":memory:") as db:
        db.row_factory=sqlite3.Row
        db.executescript(DDL)
        for t in final["turns"]:index_turn(db,t)
        assert audit_index(db)["indexed_events"]==sum(len(source_entries(t["packet"])) for t in final["turns"])
        e=final["turns"][-1]["packet"]["consequences"][0]
        assert source(db,e["id"])["entry"]==e
    # Fresh native restore retains all autonomous messages.
    restored=persistence_scene_factory()
    await restore_native_session(pair,scene=restored,scope="synthetic")
    assert [m.id for m in restored.history]==[m["id"] for m in final["native_scene"]["history"]]
    with pytest.raises(ValueError,match="player decision"):
        autonomous_source(chain[-1]["candidate"],chain[-1]["approval"],base=pair,scope="synthetic")
    Path(os.environ["EDWARD_MIXED_PAIR"]).write_text(json.dumps(pair,ensure_ascii=False),encoding="utf-8")


@pytest.mark.asyncio
async def test_typed_world_command_publication(persistence_scene_factory,tmp_path):
    """Actual subprocess proposal + both durable reviews + paired publication.

    All semantic judgments here are fixture assertions, not a model score.
    """
    import uuid
    from local_web.store import Store,Conflict
    from local_web.jobs import Jobs
    from local_web.native_worker import step,policy,narrative_local
    from local_web.world_review import evidence,RULES
    from local_web.world_review_queue import tick as world_tick,WorldQueue
    from local_web.native_quality import build_brief
    from local_web.quality_queue import QualityQueue
    from local_web.quality_worker import tick as quality_tick
    from local_web.review_console import snapshot,accept
    from local_web.archive_audit import audit,verified_backup
    from integrations.adventure_scene_quality import review,CRITERIA
    from integrations.adventure_narrative_context import export_context

    original=Store(Path(os.environ["EDWARD_CONTINUATION_DB"])).native_history()
    path=tmp_path/"strict.sqlite3"
    store=Store(path);store.enable_native();store.enable_quality();store.enable_world_review()
    cfg=policy(python=os.environ["EDWARD_WEB_CONCORDIA_PYTHON"])
    profile={"fixture":"world"}

    def pass_world(candidate,selected):
        material=evidence(candidate,store.native_base())
        response={"evidence_hash":material["hash"],
            "criteria":{k:{"verdict":"pass","reason":"Fixture advisory judgment of exact source only.","refs":["coverage"]} for k in RULES},
            "visibility":[{"id":x["entry"]["id"],"hash":x["hash"],
                "verdict":"visible" if x["entry"]["id"] in selected else "private",
                "reason":"Fixture source visibility selection, not model qualification.",
                "refs":["journal:"+str(x["entry"]["id"])]} for x in material["packet"]["selectable"]]}
        class Critic:
            def sample_text(self,prompt,**kwargs):return json.dumps(response)
        assert world_tick(store,profile,model_factory=Critic)=="passed"

    def quality_material(ctx,draft,world,previous,stop):
        events=ctx["packet"]["turn"]["packet"]["consequences"]
        speakers=sorted({e["actor"] for e in events if e["kind"]=="npc_resolution"})
        inputs={"witnesses":[{"actor":a,"known_events":[e["id"] for e in events if e["actor"]==a],
            "presence_memory":[],"emotional_state":{},"personal_scenes":[],
            "communication":"speech","voice":"Fixture native speech."} for a in speakers],"motifs":[]}
        if previous is None:inputs.update(previous_pressure="low",recent_modes=[])
        brief=build_brief(ctx,world,inputs,previous=previous)
        b=brief["packet"];ids=[x["id"] for x in draft["blocks"]]
        plan={"direction":{"brief_hash":b["direction"]["hash"],"mode":"investigation",
                "beats":[{"event_ids":ids,"emphasis":"Observe exact native fixture event."}],"stop_reason":stop},
              "continuity":{"brief_hash":b["continuity"]["hash"],"entry_pressure":b["previous_pressure"],
                "exit_pressure":"low","presence_beats":[],"motif_beats":[],
                "hook":{"mode":"investigation","event_ids":ids,
                    "stake":"The crossing remains unresolved.","open_question":"What can the traveler learn?",
                    "next_pressure":"Retain the actual next control boundary."}}}
        ref={"id":ids[0],"excerpt":draft["blocks"][0]["text"][:1000]}
        assessment={k:{"verdict":"pass","reason":"Fixture exact source judgment, not semantic model qualification.","evidence":[ref]} for k in CRITERIA}
        performance=[]
        for a in speakers:
            e=next(e for e in events if e["actor"]==a and e["kind"]=="npc_resolution")
            d=next(x for x in draft["blocks"] if x["id"]==e["id"])
            performance.append({"actor":a,"channel":"speech","evidence":{"id":d["id"],"excerpt":d["text"][:1000]},
                "lasting_effect":"Fixture retains the actual NPC decision."})
        return inputs,brief,plan,assessment,performance

    for bundle in original:
        bundle=copy.deepcopy(bundle)
        req=str(uuid.uuid4());candidate=bundle["candidate"];approval=bundle["approval"]
        base=store.native_base();previous=store.native_previous()
        store.send("chronicles",req,candidate["packet"]["action"])
        jobs=Jobs(store);jobs.begin(req,cfg);jobs.move(req,"proposing","world_review",artifact=candidate)
        pass_world(candidate,{e["id"] for e in approval["packet"]["turn"]["packet"]["consequences"]})
        assert WorldQueue(store).accept(req,evidence_text=approval["packet"]["evidence"])==approval
        jobs.move(req,"approved","drafting")
        draft=narrative_local(jobs.current(),base,cfg)
        jobs.move(req,"drafting","narrative_review",artifact=draft)
        ctx=export_context(candidate,approval,base=base)
        inputs,brief,plan,assessment,performance=quality_material(ctx,draft,candidate["packet"]["world"],previous,"natural_pause")
        receipt=review(ctx,brief,draft,**plan,assessment=assessment,witness_performance=performance,reviewer="fixture")
        bundle["quality"]={"brief":brief,"receipt":receipt};bundle["narrative"]=receipt["packet"]["native_review"]
        assert store.native_publish(req,bundle)["revision"]==candidate["packet"]["revision"]
    base=store.native_base();previous=store.native_previous()
    assert base==original[-1]["pair"]
    prepared=None
    if "EDWARD_PREPARED_CREATOR" in os.environ:
        # Original creator fixture proposal produced by the independent
        # Talemate process; use existing console in Concordia environment.
        import subprocess
        from scripts.native_session import worker_env
        from local_web.native_preparation import at
        from local_web.jobs import sealed
        directory=tmp_path/"prepared-data";directory.mkdir()
        strict_db=directory/"chat.sqlite3"
        verified_backup(path,strict_db)
        path=strict_db;store=Store(path)
        root=Path(__file__).resolve().parents[2]
        # Installed test file lives in vendor/talemate/tests/prompts.
        root=Path(os.environ["GITHUB_WORKSPACE"])
        decision=tmp_path/"creation-decision.json"
        decision.write_text(sealed({"reviewer":"Fixture independently reviewed all creation aspects."}),encoding="utf-8")
        args=[cfg["python"],"-m","local_web.review_console","--data",str(directory),
            "preparation-accept","--kind","creation","--file",os.environ["EDWARD_PREPARED_CREATOR"],
            "--decision",str(decision),"--attest-reviewed"]
        env=worker_env(os.pathsep.join(map(str,(root,root/"vendor"/"concordia"))))
        result=subprocess.run(args,cwd=root,env=env,capture_output=True,text=True,timeout=300)
        assert result.returncode==0,result.stderr[-5000:]
        store=Store(path)
        with store.db() as db:prepared=at(db,base["sha256"])
        assert prepared and store.native_base()==base
        assert audit(path)["storage"]["reviewed_preparation_records"]==1
        assert "Hides a private debt." not in json.dumps(store.page("chronicles",include_world=True))
        again=subprocess.run(args,cwd=root,env=env,capture_output=True,text=True,timeout=300)
        assert again.returncode!=0
    req=str(uuid.uuid4())
    store.send("chronicles",req,"Продолжай",command="continue_world")
    assert store.send("chronicles",req,"Продолжай",command="continue_world")["request_id"]==req
    with pytest.raises(Conflict):store.send("chronicles",req,"Продолжай")
    store=Store(path)
    assert Jobs(store).current()["command"]=="continue_world"
    assert step(store,cfg)=="world_review"
    candidate=Jobs(store).current()["candidate"]
    assert candidate["packet"]["action"] is None and candidate["packet"]["revision"]==3
    assert candidate["packet"].get("preparation")==prepared
    if prepared is not None:
        from integrations.adventure_turn_review import _native_ledger
        assert "Ivena" in _native_ledger(candidate["packet"]["world"]["packet"])["npcs"]
        assert "Ivena" not in _native_ledger(base["packet"]["world"]["packet"])["npcs"]
        from local_web.native_preparation import require_candidate
        omitted=copy.deepcopy(candidate);del omitted["packet"]["preparation"]
        with store.db() as db:
            with pytest.raises(Conflict):require_candidate(db,req,omitted)
    assert store.native_base()==base
    pass_world(candidate,{x["entry"]["id"] for x in candidate["packet"]["entries"]})
    package=snapshot(store,req)
    assert package["packet"]["command"]=="continue_world" and package["packet"]["action"] is None
    with pytest.raises(ValueError):
        await accept(store,package,attest=True,evidence_text="Fixture explicitly reviews the candidate.")
    assert (await accept(store,package,attest=True,evidence_text="Fixture explicitly reviews the candidate.",
                         boundary="player_decision"))["status"]=="world_approved"
    assert step(store,cfg)=="narrative_review"
    row=Jobs(store).current();draft=row["draft"]
    assert draft["player_action"] is None
    ctx=export_context(row["candidate"],row["approval"],base=base)
    if prepared is not None:
        assert "npc_creation_review" not in json.dumps(ctx)
        assert "Hides a private debt." not in _plan(ctx,style_version=2)[3]
    inputs,brief,plan,assessment,performance=quality_material(ctx,draft,candidate["packet"]["world"],previous,"player_decision")
    invalid=copy.deepcopy(plan);invalid["direction"]["stop_reason"]="natural_pause"
    with pytest.raises(ValueError,match="boundary"):
        review(ctx,brief,draft,**invalid,assessment=assessment,witness_performance=performance,reviewer="fixture")
    critic_profile={"fixture":"narrative"}
    assert QualityQueue(store).enqueue(req,inputs,plan,critic_profile)==1
    class QualityCritic:
        def sample_text(self,prompt,**kwargs):
            return json.dumps({"brief_hash":brief["hash"],"draft_hash":digest(draft),
                "assessment":assessment,"witness_performance":performance})
    assert quality_tick(store,critic_profile,model_factory=QualityCritic)=="passed"
    assert store.native_base()==base
    package=snapshot(store,req)
    result=await accept(store,package,attest=True,evidence_text="Fixture checks exact reviewed prose and control boundary.",
                        scene_factory=persistence_scene_factory)
    assert result=={"revision":3,"canonical":False}
    store=Store(path)
    turn=store.native_base()["packet"]["turns"][-1]["packet"]
    assert turn["action"] is None and turn["boundary"]=="player_decision"
    with pytest.raises(Conflict):store.send("chronicles",str(uuid.uuid4()),"Продолжай",command="continue_world")
    checked=audit(path)
    assert checked["revision"]==3
    assert checked["storage"]["reviewed_preparation_records"]==int(prepared is not None)
    assert verified_backup(path,tmp_path/"strict-backup.sqlite3")["head_pair"]==store.native_base()["sha256"]
    assert Store(tmp_path/"strict-backup.sqlite3").native_base()==store.native_base()
