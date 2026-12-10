"""Same native Adventure world/scene boundary and original Talemate loader."""
import copy
import json
import os
from pathlib import Path
import pytest

from conftest import persistence_scene_factory
from talemate.character import Character
from talemate.knowledge.perspectives import source_reference,select_character_view
from integrations.adventure_talemate_checkpoint import (
    archive_reviewed_source,pair_checkpoint,restore_native_scene,validate_pair,
)
from integrations.adventure_talemate_knowledge import import_disclosure
from integrations.adventure_checkpoint import _digest


def read(key):
    return json.loads(Path(os.environ[key]).read_text(encoding="utf-8"))


@pytest.mark.asyncio
async def test_joint_native_checkpoint(persistence_scene_factory):
    world=read("EDWARD_WORLD_CHECKPOINT")
    turn=read("EDWARD_SCENE_HANDOFF")
    notice=read("EDWARD_SCENE_NOTICE")
    p=turn["packet"]
    native=world["packet"]["native_adventure"]
    ledger=native["game_masters"]["AdventureGM"]["components"]["context_components"]["__world_ledger__"]
    assert ledger["knowledge_policy"]=="directed-observation-v1"
    assert ledger["movement_policy"]=="guarded-turns-v1"
    assert ledger["journey_policy"]=="scheduled-cold-v1"
    assert ledger["player_location_id"]=="river_station"
    journey=world["packet"]["journeys"]
    assert journey["minute"]==world["packet"]["minute"]
    assert len(journey["trips"])==1
    assert journey["trips"][0]["actor"]=="Oren"
    assert journey["trips"][0]["due"]>journey["minute"]
    scene=persistence_scene_factory()
    scene.knowledge_eligibility="perception"
    scene.name="Diagnostic combined checkpoint"
    scene.project_name="diagnostic_combined"
    scene.character_data={n:Character(name=n,is_player=(n==p["viewer"]))
                          for n in (p["viewer"],"Tarin","Mera")}
    assert archive_reviewed_source(scene,turn,scope="synthetic")==1+len(p["consequences"])
    private=import_disclosure(notice,scene=scene,scope="synthetic",expected_run_id=p["run_id"])
    saved=pair_checkpoint(world,turn,scene,scope="synthetic")
    serialized=json.dumps(saved,allow_nan=False)
    assert "OFFSCREEN_PRIVATE_871" in serialized
    assert "OFFSCREEN_PRIVATE_871" not in json.dumps(saved["packet"]["native_scene"])
    assert "edward_transit_" not in json.dumps(saved["packet"]["native_scene"])
    assert validate_pair(saved)["world"]==world
    assert scene.ts==world["packet"]["minute"]*60
    # Wrong boundary and changed source are rejected before restore.
    corrupt=copy.deepcopy(saved)
    corrupt["packet"]["native_scene"]["ts"]+=60
    corrupt["sha256"]=_digest(corrupt["packet"])
    with pytest.raises(ValueError):
        validate_pair(corrupt)
    corrupt=copy.deepcopy(saved)
    corrupt["packet"]["native_scene"]["history"][0]["message"]="Unchosen action."
    corrupt["sha256"]=_digest(corrupt["packet"])
    with pytest.raises(ValueError):
        validate_pair(corrupt)
    fresh=persistence_scene_factory()
    await restore_native_scene(json.loads(serialized),scene=fresh,scope="synthetic")
    assert [m.message for m in fresh.history]==[p["action"]["text"],*[e["text"] for e in p["consequences"]]]
    assert fresh.ts==scene.ts
    for message in fresh.history:
        ref=source_reference(fresh,"message",message.id)
        assert select_character_view(fresh,ref,p["viewer"]).text==message.message
        assert select_character_view(fresh,ref,"Mera").status=="omitted"
    ref=source_reference(fresh,"disclosure",private.id)
    assert select_character_view(fresh,ref,"Tarin").text==private.text
    assert select_character_view(fresh,ref,p["viewer"]).status=="unavailable"
    assert import_disclosure(notice,scene=fresh,scope="synthetic",expected_run_id=p["run_id"]).id==private.id
    assert len(fresh.knowledge.disclosures)==1
    # Return the exact director-only paired snapshot to the independent
    # Concordia process after actual Talemate scene restoration passed.
    if os.getenv("EDWARD_PAIRED_OUTPUT"):
        Path(os.environ["EDWARD_PAIRED_OUTPUT"]).write_text(serialized,encoding="utf-8")


@pytest.mark.asyncio
async def test_reviewed_legacy_history_is_native_private_reference_archive(persistence_scene_factory):
    from test_canon_migration_history import inputs
    from integrations.canon_migration_history import inventory,review_history
    from integrations.adventure_migration_history import import_history
    capture,decisions,_=inputs()
    inv=inventory(capture)
    reviewed=review_history(capture,inv,viewer="Traveler",decisions=decisions,reviewer="fixture")
    scene=persistence_scene_factory()
    scene.knowledge_eligibility="perception"
    scene.character_data={"Traveler":Character(name="Traveler",is_player=True),
                          "Sailor":Character(name="Sailor",is_player=False)}
    report=import_history(capture,inv,reviewed,scene=scene,scope="synthetic")
    assert report["count"]==1 and not report["canonical_activation_allowed"]
    msg=scene.history[0]
    assert msg.message=="The traveler heard a promise."
    assert msg.meta["edward_legacy_source"]["source_hash"]=="new"
    ref=source_reference(scene,"message",msg.id)
    assert select_character_view(scene,ref,"Traveler").text==msg.message
    assert select_character_view(scene,ref,"Sailor").status=="omitted"
    assert "REVOKED_VERSION_968" not in scene.json
    assert "OFFSCREEN_SECRET_968" not in scene.json
    assert scene.ts==scene.start_ts==0
    with pytest.raises(ValueError):
        import_history(capture,inv,reviewed,scene=scene,scope="synthetic")
