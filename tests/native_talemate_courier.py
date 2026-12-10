"""Import the genuine native physical receipt, not a constructed report."""
import copy
import json
import os
from pathlib import Path
import pytest
from conftest import persistence_scene_factory
from talemate.character import Character
from talemate.knowledge.perspectives import source_reference,select_character_view
from talemate.load import load_scene_from_data
from integrations.adventure_talemate_knowledge import import_disclosure
from core.turns import digest

RUN="integration-test-courier-run"
SECRET="SEALED_REPORT_881"

@pytest.mark.asyncio
async def test_physical_receipt_preserves_author_courier_and_audience(persistence_scene_factory):
    envelope=json.loads(Path(os.environ["EDWARD_COURIER_HANDOFF"]).read_text(encoding="utf-8"))
    report=envelope["packet"]["report"]
    contact=report["contact"]
    assert contact["received_minute"]-contact["entrusted_minute"]>=30
    scene=persistence_scene_factory()
    scene.knowledge_eligibility="perception"
    scene.name="Diagnostic physical receipt"
    scene.project_name="diagnostic_courier"
    scene.character_data={n:Character(name=n,is_player=(n=="Diagnostic traveler"))
        for n in ("Diagnostic traveler","Tarin","Mera","Oren")}
    d=import_disclosure(envelope,scene=scene,scope="synthetic",expected_run_id=RUN)
    assert d.audience==("Tarin",)
    assert "attributed to Mera" in d.text
    assert "carried by Oren" in d.text
    assert "storehouse" in d.text
    assert SECRET in d.text
    assert not scene.history
    ref=source_reference(scene,"disclosure",d.id)
    assert select_character_view(scene,ref,"Tarin").text==d.text
    for actor in ("Mera","Oren","Diagnostic traveler"):
        assert select_character_view(scene,ref,actor).status=="unavailable"
    fresh=persistence_scene_factory()
    await load_scene_from_data(fresh,json.loads(scene.json),name="diagnostic-courier.json")
    assert import_disclosure(envelope,scene=fresh,scope="synthetic",expected_run_id=RUN).id==d.id
    assert len(fresh.knowledge.disclosures)==1
    assert not fresh.history
    ref=source_reference(fresh,"disclosure",d.id)
    assert SECRET in select_character_view(fresh,ref,"Tarin").text
    assert select_character_view(fresh,ref,"Diagnostic traveler").status=="unavailable"
    invalid=copy.deepcopy(envelope)
    invalid["packet"]["report"]["contact"]["received_minute"]+=1
    invalid["hash"]=digest(invalid["packet"])
    with pytest.raises(ValueError):
        import_disclosure(invalid,scene=fresh,scope="synthetic",expected_run_id=RUN)
