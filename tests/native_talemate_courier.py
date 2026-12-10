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

@pytest.mark.parametrize("env,run,viewer,secret",[
    ("EDWARD_COURIER_HANDOFF",RUN,"Tarin",SECRET),
    ("EDWARD_TREATY_HANDOFF","integration-test-treaty-courier-run","Lio","Private diagnostic treaty terms."),
    ("EDWARD_TREATY_WITHHELD","integration-test-treaty-courier-run-withhold-terms","Lio","having accepted agreement"),
    ("EDWARD_TREATY_FALSE","integration-test-treaty-courier-run-false-rejection","Lio","having rejected agreement"),
])
@pytest.mark.asyncio
async def test_physical_receipt_preserves_author_courier_and_audience(persistence_scene_factory,env,run,viewer,secret):
    envelope=json.loads(Path(os.environ[env]).read_text(encoding="utf-8"))
    report=envelope["packet"]["report"]
    contact=report["contact"]
    assert contact["received_minute"]-contact["entrusted_minute"]>=30
    if viewer=="Lio":
        assert contact["received_minute"]-contact["entrusted_minute"]>=240
        assert report["evidence"].startswith("native-political:")
        assert "past decision, not its current status" in report["claim"]
    scene=persistence_scene_factory()
    scene.knowledge_eligibility="perception"
    scene.name="Diagnostic physical receipt"
    scene.project_name="diagnostic_courier"
    scene.character_data={n:Character(name=n,is_player=(n=="Diagnostic traveler"))
        for n in ("Diagnostic traveler","Tarin","Mera","Oren","Lio")}
    d=import_disclosure(envelope,scene=scene,scope="synthetic",expected_run_id=run)
    assert d.audience==(viewer,)
    assert "attributed to Mera" in d.text
    assert "carried by Oren" in d.text
    assert "storehouse" in d.text
    assert secret in d.text
    if env in ("EDWARD_TREATY_WITHHELD","EDWARD_TREATY_FALSE"):
        assert "Private diagnostic treaty terms." not in d.text
        assert "Knowingly claim" not in d.text
        assert "claim, not independently established fact" in d.text
    assert not scene.history
    ref=source_reference(scene,"disclosure",d.id)
    assert select_character_view(scene,ref,viewer).text==d.text
    for actor in set(scene.character_data)-{viewer}:
        assert select_character_view(scene,ref,actor).status=="unavailable"
    fresh=persistence_scene_factory()
    await load_scene_from_data(fresh,json.loads(scene.json),name="diagnostic-courier.json")
    assert import_disclosure(envelope,scene=fresh,scope="synthetic",expected_run_id=run).id==d.id
    assert len(fresh.knowledge.disclosures)==1
    assert not fresh.history
    ref=source_reference(fresh,"disclosure",d.id)
    restored=select_character_view(fresh,ref,viewer).text
    assert secret in restored
    if env in ("EDWARD_TREATY_WITHHELD","EDWARD_TREATY_FALSE"):
        assert "Private diagnostic treaty terms." not in restored
        assert "Knowingly claim" not in restored
    assert select_character_view(fresh,ref,"Diagnostic traveler").status=="unavailable"
    invalid=copy.deepcopy(envelope)
    invalid["packet"]["report"]["contact"]["received_minute"]+=1
    invalid["hash"]=digest(invalid["packet"])
    with pytest.raises(ValueError):
        import_disclosure(invalid,scene=fresh,scope="synthetic",expected_run_id=run)
