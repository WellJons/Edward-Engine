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
