"""Native Talemate session continuity from independent Adventure rehearsal."""
import copy
import json
import os
from pathlib import Path
import pytest
from talemate.character import Character
from talemate.scene_message import TimePassageMessage
from talemate.knowledge.perspectives import source_reference,select_character_view
from integrations.adventure_talemate_checkpoint import (
    archive_reviewed_source,pair_checkpoint,restore_native_scene,
    append_reviewed_source,pair_session_checkpoint,validate_session,
    restore_native_session,
)
from integrations.adventure_checkpoint import _digest
from integrations.adventure_turn_review import stage,approve,archive_candidate
from integrations.adventure_narrative_context import export_context,checked_context
from core.turns import digest
from integrations.adventure_talemate_scene import draft_turn,review_draft,approved_readout
from .test_edward_native_scene import mock_scene,active_context,narrator_agent,setup_agents
from .test_narrator_templates import (
    mock_editor_agent,mock_conversation_agent,mock_narrator_agent_for_registry,
)

def source():
    return json.loads(Path(os.environ["EDWARD_NATIVE_SESSION"]).read_text(encoding="utf-8"))

@pytest.mark.asyncio
async def test_two_native_turns_and_cumulative_restore(persistence_scene_factory,monkeypatch):
    data=source()
    first,second=data["turns"]
    viewer=first["packet"]["viewer"]
    scene=persistence_scene_factory()
    scene.knowledge_eligibility="perception"
    scene.name="Diagnostic native session"
    scene.project_name="diagnostic_native_session"
    scene.character_data={n:Character(name=n,is_player=(n==viewer))
                          for n in (viewer,"Tarin","Mera")}
    first_candidate=stage(data["first_world"],base=None,action=first["packet"]["action"]["text"],scope="synthetic")
    first_approval=approve(first_candidate,base=None,
        reviewed_hashes={e["id"]:digest(e) for e in first["packet"]["consequences"]},
        world_hash=data["first_world"]["sha256"],evidence="fixture:first reviewed turn",scope="synthetic")
    first_pair=archive_candidate(scene,first_candidate,first_approval,base=None,scope="synthetic")
    old=pair_checkpoint(data["first_world"],first,scene,scope="synthetic")
    resumed=persistence_scene_factory()
    old_before=copy.deepcopy(old)
    await restore_native_scene(old,scene=resumed,scope="synthetic")
    assert old==old_before
    old_ids=[m.id for m in resumed.history]
    candidate=stage(data["world"],base=first_pair,action=second["packet"]["action"]["text"],scope="synthetic")
    hashes={e["id"]:digest(e) for e in second["packet"]["consequences"]}
    kw=dict(base=first_pair,reviewed_hashes=hashes,world_hash=data["world"]["sha256"],
            evidence="fixture:explicit director review",scope="synthetic")
    with pytest.raises(ValueError):
        approve(candidate,**(kw|{"world_hash":"wrong"}))
    with pytest.raises(ValueError):
        approve(candidate,**(kw|{"reviewed_hashes":{next(iter(hashes)):"wrong"}}))
    with pytest.raises(ValueError):
        approve(candidate,**(kw|{"base":None}))
    approval=approve(candidate,**kw)
    first_before=copy.deepcopy(first_pair)
    pair=archive_candidate(resumed,candidate,approval,base=first_pair,scope="synthetic")
    assert first_pair==first_before
    assert pair["packet"]["turns"]==data["turns"]
    assert [m.id for m in resumed.history[:len(old_ids)]]==old_ids
    assert resumed.ts==second["packet"]["minute"]*60
    assert len([m for m in resumed.history if isinstance(m,TimePassageMessage)])==1
    assert pair==pair_session_checkpoint(data["world"],data["turns"],resumed,scope="synthetic")
    # Production fast-play uses a plain Scene, not persistence_scene_factory
    # (which silently bootstraps a mock agent stack).
    from talemate.tale_mate import Scene
    from talemate import instance
    from integrations.adventure_talemate_checkpoint import restore_source_archive
    from unittest.mock import patch
    plain=Scene()
    with patch.object(instance,"get_agent",side_effect=AssertionError("Archive must not require agents")):
        restore_source_archive(first_pair,scene=plain,scope="synthetic")
        plain_pair=archive_candidate(plain,candidate,approval,base=first_pair,scope="synthetic")
        assert validate_session(plain_pair)["turns"]==data["turns"]
        assert [m.id for m in plain.history[:len(old_ids)]]==old_ids
        assert plain.ts==resumed.ts
        reloaded=Scene()
        restore_source_archive(plain_pair,scene=reloaded,scope="synthetic")
        assert [m.id for m in reloaded.history]==[m.id for m in plain.history]
    native=pair["packet"]["native_scene"]
    assert "REMOTE_PRIVATE_SESSION_478" not in json.dumps(native)
    assert "UNREVIEWED_MOVEMENT_478" not in json.dumps(native)
    assert "Observe the brass hinge." not in json.dumps(native)
    assert validate_session(pair)["world"]==data["world"]
    for change in ("time","old_action"):
        bad=copy.deepcopy(pair)
        history=bad["packet"]["native_scene"]["history"]
        if change=="time":
            next(m for m in history if m["typ"]=="time")["ts"]+=60
        else:
            history[0]["message"]="Unchosen action."
        bad["sha256"]=_digest(bad["packet"])
        with pytest.raises(ValueError):
            validate_session(bad)
    fresh=persistence_scene_factory()
    pair_before=copy.deepcopy(pair)
    await restore_native_session(pair,scene=fresh,scope="synthetic")
    assert pair==pair_before
    assert validate_session(json.loads(json.dumps(pair,allow_nan=False)))["world"]==data["world"]
    assert [m.id for m in fresh.history]==[m.id for m in resumed.history]
    assert fresh.ts==resumed.ts
    for m in fresh.history:
        ref=source_reference(fresh,"message",m.id)
        assert select_character_view(fresh,ref,viewer).text==m.message
        assert select_character_view(fresh,ref,"Mera").status=="omitted"
    p=second["packet"]
    draft={"scope":"synthetic","run_id":p["run_id"],"revision":p["revision"],
           "context_hash":second["hash"],"player_action":p["action"]["text"],
           "blocks":[{"id":e["id"],"kind":e["kind"],"text":e["text"],
                      "verbatim":e["kind"]=="npc_resolution"} for e in p["consequences"]],
           "status":"needs_review","world_changed":False,"history_committed":False}
    receipt=review_draft(second,draft,reviewed_hash=digest(draft),
                         evidence="fixture:reviewed exact prose",scope="synthetic")
    assert approved_readout(pair,receipt)["player_action"]==p["action"]["text"]
    if os.getenv("EDWARD_TEST_WEB_PUBLICATION")=="1":
        from local_web.native_smoke import verify_two_turn_publication
        await verify_two_turn_publication(first_candidate,first_approval,first_pair,candidate,approval,pair,receipt,scene_factory=persistence_scene_factory)
    if os.getenv("EDWARD_WEB_CONCORDIA_PYTHON"):
        from local_web.native_smoke import verify_worker_pipeline
        await verify_worker_pipeline(persistence_scene_factory,os.environ["EDWARD_WEB_CONCORDIA_PYTHON"])
    with pytest.raises(ValueError):
        approved_readout(first_pair,receipt)
    context=export_context(candidate,approval,base=first_pair)
    assert checked_context(context)["prior"]==[first]
    assert checked_context(context)["turn"]==second
    # Original Talemate planning state on exact approved history, never
    # plan_expand_beats (which would write a second story).
    from integrations.adventure_talemate_arcs import prepare as arc_prepare,revise as arc_revise,store_private
    from talemate.agents.director.plan.util import get_plan
    prev_packet={"scope":"synthetic","turn":first,"prior":[]}
    prev_context={"packet":prev_packet,"hash":digest(prev_packet)}
    anchor=first["packet"]["consequences"][0]["id"]
    def opportunity(title,tension):
        return {"mode":"investigation","type":"narration","tension":tension,"pacing":"moderate",
            "anchors":[anchor],"opportunity":title,"condition":"Only if the crossing remains a relevant concern.",
            "alternative":"Abandon if the traveler chooses a different route."}
    specs=[opportunity("Inspect the crossing opportunity "+str(i),v) for i,v in enumerate([.2,.7,.3,.2,.6,.8])]
    arc=arc_prepare(prev_context,specs=specs,reviewer="fixture:conditional direction",scope="synthetic",max_chunk_size=3)
    assert len(arc["packet"]["chunks"])==2
    assert all(not x["arc"]["close_arc"] for x in arc["packet"]["chunks"])
    plan=arc["packet"]["plan"]
    actual=p["consequences"][0]
    outcomes=[{"id":plan["tasks"][0]["id"],"status":"completed","source_id":actual["id"],
        "source_hash":digest(actual),"reason":"Actual reviewed ferry chain observation."},
        {"id":plan["tasks"][1]["id"],"status":"skipped","source_id":actual["id"],
         "source_hash":digest(actual),"reason":"Fixture alternate opportunity is no longer relevant."}]
    next_arc=arc_revise(prev_context,context,arc,outcomes=outcomes,
        new_specs=[opportunity("Adapt to the newly reviewed result",.4)],
        reviewer="fixture:reviewed consequences",scope="synthetic")
    tasks=next_arc["packet"]["plan"]["tasks"]
    assert tasks[0]["status"]=="completed" and tasks[1]["status"]=="skipped"
    assert all(x["status"]=="pending" for x in tasks[2:])
    assert not next_arc["packet"]["publication_allowed"]
    bad=copy.deepcopy(outcomes); bad[0]["source_hash"]="wrong"
    with pytest.raises(ValueError):
        arc_revise(prev_context,context,arc,outcomes=bad,new_specs=[],reviewer="fixture",scope="synthetic")
    # Keep the actual active archive intact; plans have their own scene.
    from talemate.tale_mate import Scene
    detached=Scene()
    plan_id=store_private(detached,next_arc,scope="synthetic")
    assert get_plan(detached,plan_id).model_dump(mode="json")==next_arc["packet"]["plan"]
    assert not detached.history
    assert "plans" not in resumed.agent_state.get("director",{})
    from integrations.adventure_scene_quality import prepare,review,readout,CRITERIA
    qdraft=copy.deepcopy(draft)
    qdraft["history_hash"]=digest([first])
    brief=prepare(context,witnesses=[],motifs=[],previous_pressure="low",recent_modes=[])
    b=brief["packet"]
    event_ids=[e["id"] for e in p["consequences"]]
    direction={"brief_hash":b["direction"]["hash"],"mode":"investigation",
        "beats":[{"event_ids":event_ids,"emphasis":"Observe the actual ferry fittings."}],
        "stop_reason":"natural_pause"}
    continuity={"brief_hash":b["continuity"]["hash"],"entry_pressure":"low","exit_pressure":"low",
        "presence_beats":[],"motif_beats":[],"hook":{"mode":"investigation","event_ids":event_ids,
        "stake":"The crossing remains unresolved.","open_question":"What can the traveler learn next?",
        "next_pressure":"Only a genuine next choice may advance."}}
    ref={"id":qdraft["blocks"][0]["id"],"excerpt":qdraft["blocks"][0]["text"][:1000]}
    judgments={k:{"verdict":"pass","reason":"Fixture-only reviewed source and exact performance.",
        "evidence":[ref]} for k in CRITERIA}
    kw=dict(direction=direction,continuity=continuity,assessment=judgments,
        witness_performance=[],reviewer="fixture:quality contract, not live inference")
    quality=review(context,brief,qdraft,**kw)
    assert readout(pair,context,brief,quality)["quality_reviewed"] is True
    assert "witness_performance" not in readout(pair,context,brief,quality)
    with pytest.raises(ValueError):
        readout(pair,context,brief,receipt)
    bad_judgments=copy.deepcopy(judgments)
    bad_judgments["immersion"]["verdict"]="fail"
    rejected=review(context,brief,qdraft,**(kw|{"assessment":bad_judgments}))
    assert rejected["status"]=="rejected"
    with pytest.raises(ValueError):
        readout(pair,context,brief,rejected)
    changed_draft=copy.deepcopy(qdraft)
    changed_draft["history_hash"]=digest([])
    with pytest.raises(ValueError,match="history"):
        review(context,brief,changed_draft,**kw)
    assert "REMOTE_PRIVATE_SESSION_478" not in json.dumps(context)
    assert "UNREVIEWED_MOVEMENT_478" not in json.dumps(context)
    assert "native_adventure" not in json.dumps(context)
    changed=copy.deepcopy(context)
    changed["packet"]["prior"]=[]
    changed["hash"]=digest(changed["packet"])
    with pytest.raises(ValueError):
        checked_context(changed)
    from talemate.client.ollama import OllamaClient
    from scripts.native_narrator import render_local
    seen=[]
    async def response(self,prompt,*args,**kwargs):
        seen.append(str(prompt))
        return "The ferry fittings are visible."
    monkeypatch.setenv("OLLAMA_HOST","http://127.0.0.1:11434")
    monkeypatch.setattr(OllamaClient,"send_prompt",response)
    rendered=await render_local(second,model="diagnostic",max_context=4096,context=context)
    assert rendered["history_hash"]==digest([first])
    assert seen
    for prompt in seen:
        assert first["packet"]["consequences"][0]["text"] in prompt
        assert "REMOTE_PRIVATE_SESSION_478" not in prompt
        assert "UNREVIEWED_MOVEMENT_478" not in prompt
        assert "Observe the brass hinge." not in prompt
    receipt=review_draft(second,rendered,reviewed_hash=digest(rendered),
                        evidence="fixture:reviewed continuity",scope="synthetic")
    assert approved_readout(pair,receipt)["revision"]==2
    altered=copy.deepcopy(rendered)
    altered["history_hash"]=digest([])
    receipt=review_draft(second,altered,reviewed_hash=digest(altered),
                        evidence="fixture:wrong history",scope="synthetic")
    with pytest.raises(ValueError,match="history"):
        approved_readout(pair,receipt)
    from chromadb.api.types import EmbeddingFunction
    class CueEmbedding(EmbeddingFunction):
        def __init__(self): pass
        def __call__(self,input):
            # Hinge is the strongest match; other ferry references
            # remain nearby, while mundane reports are orthogonal.
            return [[1.,0.,0.] if "brass hinge" in t.lower()
                    else [0.8,0.6,0.] if "ferry" in t.lower()
                    else [0.,0.,1.] for t in input]
        @staticmethod
        def build_from_config(config): return CueEmbedding()
        @staticmethod
        def name(): return "edward-cue-test"
        def get_config(self): return {}
    # Reuse actual prior reviewed source and the actual native Chroma index.
    # This first check binds recall provenance to the real paired save.
    seen.clear()
    recalled=await render_local(second,model="diagnostic",max_context=4096,
                                context=context,embedding_function=CueEmbedding())
    assert recalled["recalled_sources"]==[]  # already in recent native history
    assert seen and all("Earlier witnessed events" not in p for p in seen)
    receipt=review_draft(second,recalled,reviewed_hash=digest(recalled),
                         evidence="fixture:reviewed recall",scope="synthetic")
    assert approved_readout(pair,receipt)["revision"]==2
    altered=copy.deepcopy(recalled)
    # Exercise exact prior source binding independently of recent dedup.
    old_entry=first["packet"]["consequences"][0]
    altered["recalled_sources"]=[{"entry_id":old_entry["id"],"source_hash":digest(old_entry)}]
    receipt=review_draft(second,altered,reviewed_hash=digest(altered),
                         evidence="fixture:known source reference",scope="synthetic")
    assert approved_readout(pair,receipt)["revision"]==2
    altered["recalled_sources"][0]["source_hash"]="0"*64
    receipt=review_draft(second,altered,reviewed_hash=digest(altered),
                        evidence="fixture:wrong recall",scope="synthetic")
    with pytest.raises(ValueError,match="Recall source"):
        approved_readout(pair,receipt)
    # Construct a distinct noncanonical reviewed envelope sequence to force
    # the oldest event beyond the recent prompt budget. No world is played.
    prior=[copy.deepcopy(first)]
    last=first["packet"]["consequences"][-1]["id"]
    for i in range(2,26):
        turn=copy.deepcopy(first)
        p=turn["packet"]
        p["revision"]=i
        p["minute"]+=i*5
        p["action"]["id"]=last+1
        p["action"]["text"]=f"Check routine weather report {i}."
        p["consequences"]=p["consequences"][:1]
        e=p["consequences"][0]
        e["id"]=last+2
        e["text"]=("Routine weather and supply accounts. "*120)+str(i)
        last=e["id"]
        turn["hash"]=digest(p)
        prior.append(turn)
    current=copy.deepcopy(second)
    p=current["packet"]
    p["revision"]=26
    p["minute"]=prior[-1]["packet"]["minute"]+5
    p["action"]["id"]=last+1
    p["action"]["text"]="Look again at the brass hinge."
    p["consequences"]=p["consequences"][:1]
    p["consequences"][0]["id"]=last+2
    p["consequences"][0]["text"]="The brass hinge catches the light."
    current["hash"]=digest(p)
    context2={"packet":{"scope":"synthetic","turn":current,"prior":prior}}
    context2["hash"]=digest(context2["packet"])
    seen.clear()
    await render_local(current,model="diagnostic",max_context=4096,context=context2)
    assert seen and all("The gate has a brass hinge." not in prompt for prompt in seen)
    seen.clear()
    draft2=await render_local(current,model="diagnostic",max_context=4096,
                              context=context2,embedding_function=CueEmbedding())
    target=next(e for e in first["packet"]["consequences"] if e["text"]=="The gate has a brass hinge.")
    assert any(s["entry_id"]==target["id"] for s in draft2["recalled_sources"]), (target,draft2["recalled_sources"])
    assert seen and all("The gate has a brass hinge." in prompt for prompt in seen)
    assert all("PRIVATE_ARCHIVE_FILLER" not in prompt and "REMOTE_PRIVATE_SESSION_478" not in prompt for prompt in seen)
    # The same native selection now serves the source-only Astra route.
    from integrations.adventure_history_selection import select,material,validate as validate_history
    import tempfile
    from local_web.astra_narrator import _plan
    from local_web.source_direction import validate as validate_direction
    with tempfile.TemporaryDirectory() as work:
        native_scene=persistence_scene_factory()
        native_scene.character_data={}
        native_scene.project_name="diagnostic_selection"
        selection=await select(context2,scene=native_scene,workspace=Path(work),
                               embedding_function=CueEmbedding(),budget=2048)
        m=material(context2,selection)
        assert any(e["id"]==target["id"] for e in m["recalled"])
        assert m["selected_sources"]<m["total_sources"]
        assert target["id"] not in [e["id"] for e in m["recent"]]
        plan={"context_hash":context2["hash"],"mode":"investigation",
              "beats":[{"id":e["id"],"emphasis":"sensory"} for e in current["packet"]["consequences"]],
              "history":selection}
        assert validate_direction(context2,plan)==plan
        prompt=_plan(context2,source_plan=plan,style_version=2)[-1]
        assert target["text"] in prompt and "REMOTE_PRIVATE_SESSION_478" not in prompt
        assert _plan(context2,source_plan=json.loads(json.dumps(plan)),style_version=2)[-1]==prompt
        bad=copy.deepcopy(selection);bad["packet"]["recalled"][0]["hash"]="0"*64
        bad["hash"]=digest(bad["packet"])
        with pytest.raises(ValueError):validate_history(context2,bad)
    # Reviewed summaries are not model-generated facts. Reuse the original
    # native two-level audience graph and history selection on exact spans.
    from integrations.adventure_reviewed_summaries import reviewed,validate as validate_catalog
    from integrations.adventure_history_selection import select,material
    kw={"reviewer":"fixture director","reason":"Fixture reviewed every exact source within the span.","attest":True}
    left=reviewed(context2,1,12,text="The gate has a brass hinge. Routine weather and supply accounts.",**kw)
    right=reviewed(context2,13,24,text="Routine weather and supply accounts were checked repeatedly.",**kw)
    top=reviewed(context2,1,24,text="The gate has a brass hinge; routine accounts followed.",children=[left["hash"],right["hash"]],**kw)
    catalog=[left,right,top]
    assert len(validate_catalog(context2,catalog))==3
    with tempfile.TemporaryDirectory() as work:
        native_scene=persistence_scene_factory()
        native_scene.character_data={}
        native_scene.project_name="diagnostic_summary_selection"
        selection=await select(context2,scene=native_scene,workspace=Path(work),
                               summaries=catalog,budget=1800)
        m=material(context2,selection)
        assert selection["packet"]["method"]=="talemate-layered-v1"
        assert selection["packet"]["summaries"],selection["packet"]
        assert any(s["first"]==1 for s in m["summaries"])
        assert any(e["id"]==prior[-1]["packet"]["consequences"][0]["id"] for e in m["recent"])
        assert m["summaries"][0]["text"] in (left["packet"]["text"],top["packet"]["text"])
        native_scene.character_data["Uninformed"]=Character(name="Uninformed")
        ref=source_reference(native_scene,"summary","edward-reviewed-"+top["hash"],layer=1)
        assert select_character_view(native_scene,ref,"Uninformed").status!="ready"
        assert "PRIVATE_ARCHIVE_FILLER" not in json.dumps(m)
        forged=copy.deepcopy(catalog);forged[0]["packet"]["viewer"]="Uninformed"
        forged[0]["hash"]=digest(forged[0]["packet"])
        with pytest.raises(ValueError):validate_catalog(context2,forged)
        with pytest.raises(ValueError):validate_catalog(context2,[left,top])
    # Exercise the actual local embedding adapter, mocking only Ollama's
    # network boundary. Repeated inputs must not cause another inference.
    import ollama
    from integrations.adventure_narrative_recall import local_embedding
    class EmbeddingClient:
        def __init__(self):
            self.digest="a"*64
            self.batches=[]
        def list(self):
            return {"models":[{"model":"diagnostic-embed:latest","digest":self.digest}]}
        def embed(self,*,model,input,truncate):
            assert model=="diagnostic-embed:latest" and truncate is False
            self.batches.append(list(input))
            return {"embeddings":[[1.,float(i+1)] for i,_ in enumerate(input)]}
    backend=EmbeddingClient()
    monkeypatch.setattr(ollama,"Client",lambda **kwargs:backend)
    embed=local_embedding("diagnostic-embed")
    texts=[f"Exact event {i}" for i in range(35)]
    vectors=embed(texts+[texts[0]])
    assert [len(b) for b in backend.batches]==[32,3]
    import numpy as np
    np.testing.assert_array_equal(vectors[0],vectors[-1])
    np.testing.assert_array_equal(embed([texts[1],texts[0]]),[vectors[1],vectors[0]])
    assert len(backend.batches)==2
    backend.digest="b"*64
    with pytest.raises(ValueError,match="artifact changed"):
        embed([texts[0]])
    # Force rollover at one turn using the actual saved native worlds and
    # original Talemate loader. No fabricated source or world snapshot.
    with monkeypatch.context() as m:
        import integrations.adventure_talemate_checkpoint as checkpoint
        m.setattr(checkpoint,"MAX_SESSION_TURNS",1)
        segment,rollover=checkpoint.next_segment(first_pair)
        assert rollover and segment["previous_pair"]==first_pair["sha256"]
        fresh_segment=persistence_scene_factory()
        fresh_segment.knowledge_eligibility="perception"
        fresh_segment.name="Segment 2"
        fresh_segment.project_name="diagnostic_segment"
        fresh_segment.character_data={viewer:Character(name=viewer,is_player=True)}
        segmented=archive_candidate(fresh_segment,candidate,approval,base=first_pair,scope="synthetic")
        assert segmented["packet"]["schema"]==3
        assert segmented["packet"]["segment"]==segment
        assert segmented["packet"]["turns"]==[first,second]
        assert segmented["packet"]["world"]==pair["packet"]["world"]
        assert len(segmented["packet"]["native_scene"]["history"])==1+len(second["packet"]["consequences"])
        assert checkpoint.validate_segment_extension(segmented,first_pair)==segmented["packet"]
        assert first_pair==first_before
        restored_segment=persistence_scene_factory()
        await restore_native_session(segmented,scene=restored_segment,scope="synthetic")
        assert restored_segment.ts==second["packet"]["minute"]*60
        assert [x.id for x in restored_segment.history]==[x.id for x in fresh_segment.history]
        assert readout(segmented,context,brief,quality)["quality_reviewed"]
        changed=copy.deepcopy(segmented);changed["packet"]["segment"]["previous_pair"]="a"*64
        changed["sha256"]=_digest(changed["packet"])
        with pytest.raises(ValueError):
            checkpoint.validate_segment_extension(changed,first_pair)
        changed=copy.deepcopy(segmented);changed["packet"]["segment"]["prefix_hash"]="a"*64
        changed["sha256"]=_digest(changed["packet"])
        with pytest.raises(ValueError):
            validate_session(changed)
        if os.getenv("EDWARD_TEST_WEB_PUBLICATION")=="1":
            from local_web.native_smoke import verify_segment_publication
            verify_segment_publication(first_candidate,first_approval,first_pair,candidate,approval,segmented)
    if os.getenv("EDWARD_SESSION_OUTPUT"):
        Path(os.environ["EDWARD_SESSION_OUTPUT"]).write_text(json.dumps(pair,allow_nan=False),encoding="utf-8")

@pytest.mark.asyncio
@pytest.mark.parametrize("index",[0,1])
async def test_native_narration_for_each_approved_turn(active_context,mock_scene,index,monkeypatch):
    turn=source()["turns"][index]
    active_context.client.send_prompt.return_value="The ferry fittings are visible."
    result=await draft_turn(turn,narrator=active_context,isolated_scene=mock_scene,scope="synthetic")
    assert result["player_action"]==turn["packet"]["action"]["text"]
    assert result["status"]=="needs_review"
    assert result["history_committed"] is False
    assert not mock_scene.history
    receipt=review_draft(turn,result,reviewed_hash=digest(result),
                         evidence="fixture:semantic review",scope="synthetic")
    assert receipt["packet"]["draft"]==result
    changed=copy.deepcopy(result)
    changed["player_action"]="A different action."
    with pytest.raises(ValueError):
        review_draft(turn,changed,reviewed_hash=digest(changed),evidence="fixture:invalid",scope="synthetic")
    with pytest.raises(ValueError):
        review_draft(turn,result,reviewed_hash="wrong",evidence="fixture:invalid",scope="synthetic")
    for call in active_context.client.send_prompt.call_args_list:
        prompt=str(call.args[0])
        assert "REMOTE_PRIVATE_SESSION_478" not in prompt
        assert "UNREVIEWED_MOVEMENT_478" not in prompt
        assert "Observe the brass hinge." not in prompt
    from talemate.client.ollama import OllamaClient
    from scripts.native_narrator import render_local
    from talemate.config import state
    seen=[]
    async def response(self,prompt,*args,**kwargs):
        assert self.model=="diagnostic:latest"
        assert self.api_url=="http://127.0.0.1:11434"
        seen.append(str(prompt))
        return "The ferry fittings are visible."
    monkeypatch.setenv("OLLAMA_HOST","http://127.0.0.1:11434")
    monkeypatch.setattr(OllamaClient,"send_prompt",response)
    before=state.CONFIG
    rendered=await render_local(turn,model="diagnostic",max_context=4096)
    assert state.CONFIG is before
    assert rendered["status"]=="needs_review"
    assert rendered["history_committed"] is False
    assert rendered["player_action"]==turn["packet"]["action"]["text"]
    assert seen
    for prompt in seen:
        assert "REMOTE_PRIVATE_SESSION_478" not in prompt
        assert "UNREVIEWED_MOVEMENT_478" not in prompt


@pytest.mark.asyncio
async def test_native_narrator_retains_preceding_same_scene_without_future_leak(monkeypatch):
    from talemate.client.ollama import OllamaClient
    from scripts.native_narrator import render_local
    original=copy.deepcopy(source()["turns"][0])
    p=original["packet"]
    first=p["consequences"][0]
    first["text"]="The old bell rings; the traveler sees a dropped cup."
    second=copy.deepcopy(first)
    second["id"]=first["id"]+1
    second["text"]="The door opens onto an empty courtyard."
    p["consequences"]=[first,second]
    original["hash"]=digest(p)
    seen=[]
    async def response(self,prompt,*args,**kwargs):
        seen.append(str(prompt))
        return "A visible observation."
    monkeypatch.setenv("OLLAMA_HOST","http://127.0.0.1:11434")
    monkeypatch.setattr(OllamaClient,"send_prompt",response)
    rendered=await render_local(original,model="diagnostic",max_context=4096)
    assert len(rendered["blocks"])==2 and len(seen)==2
    assert first["text"] in seen[0] and second["text"] not in seen[0]
    assert first["text"] in seen[1] and second["text"] in seen[1]
    assert "Earlier in this same scene" in seen[1]
    assert "Earlier in this same scene" not in seen[0]
    assert p["action"]["text"] not in seen[1]

