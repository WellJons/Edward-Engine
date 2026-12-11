"""Read the actual native delivery package from the published-web rehearsal."""
import copy
import json
import os
from pathlib import Path
import pytest
from core.turns import digest
from local_web.native_notice import mount
from talemate.character import Character
from talemate.knowledge.perspectives import source_reference,select_character_view,validate_saved_knowledge
from talemate.knowledge.context import project_character_history
from talemate.load import load_scene_from_data

@pytest.mark.asyncio
async def test_web_delivery_remains_recipient_only_after_native_restore(persistence_scene_factory):
    package=json.loads(Path(os.environ["EDWARD_WEB_NOTICE"]).read_text(encoding="utf-8"))
    pair=json.loads(Path(os.environ["EDWARD_SESSION_OUTPUT"]).read_text(encoding="utf-8"))
    scene=persistence_scene_factory()
    scene.knowledge_eligibility="perception"
    scene.character_data={n:Character(name=n,is_player=n=="Diagnostic traveler")
                          for n in ("Tarin","Mera","Diagnostic traveler")}
    kw={"scene":scene,"expected_actor":"Tarin","expected_pair":pair["sha256"],
        "expected_world":package["packet"]["world_hash"],"expected_branch":package["packet"]["branch"],"attest":True}
    with pytest.raises(ValueError):mount(package,**(kw|{"expected_world":"0"*64}))
    with pytest.raises(ValueError):mount(package,**(kw|{"expected_branch":None}))
    with pytest.raises(ValueError):mount(package,**(kw|{"attest":False}))
    with pytest.raises(ValueError):mount(package,**(kw|{"expected_actor":"Mera"}))
    changed=copy.deepcopy(package);changed["packet"]["reports"][0]["packet"]["actor"]="Mera"
    changed["hash"]=digest(changed["packet"])
    with pytest.raises(ValueError):mount(changed,**kw)
    reports=mount(package,**kw)
    assert len(reports)==1
    d=reports[0]
    assert d.audience==("Tarin",)
    assert "REMOTE_PRIVATE_SESSION_478" in d.text
    assert "claim, not independently established fact" in d.text
    assert mount(package,**kw)[0].id==d.id
    assert not scene.history and len(scene.knowledge.disclosures)==1
    ref=source_reference(scene,"disclosure",d.id)
    assert select_character_view(scene,ref,"Tarin").text==d.text
    for actor in ("Mera","Diagnostic traveler"):
        assert select_character_view(scene,ref,actor).status=="unavailable"
        assert "REMOTE_PRIVATE_SESSION_478" not in str(project_character_history(scene,actor))
    saved=json.loads(scene.json)
    assert validate_saved_knowledge(saved).disclosures[0]==d
    fresh=persistence_scene_factory()
    await load_scene_from_data(fresh,saved,name="diagnostic-web-notice.json")
    assert mount(package,**(kw|{"scene":fresh}))[0].id==d.id
    ref=source_reference(fresh,"disclosure",d.id)
    assert select_character_view(fresh,ref,"Tarin").text==d.text
    assert select_character_view(fresh,ref,"Mera").status=="unavailable"
    assert not fresh.history
