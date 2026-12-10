"""Original Talemate isolated successor perspective from native Adventure."""
import copy
import json
import os
from pathlib import Path
import pytest
from core.turns import digest
from integrations.adventure_talemate_successor import seed_perspective
from talemate.knowledge.perspectives import validate_saved_knowledge

def test_native_successor_perspective_uses_only_exact_reviewed_memory(scene):
    data=json.loads(Path(os.environ["EDWARD_SUCCESSOR_INPUT"]).read_text(encoding="utf-8"))
    scene.knowledge_eligibility="perception"
    p=data["perspective"]
    kwargs=dict(expected_world=data["world_hash"],expected_handoff=data["handoff_hash"],
        actor=data["actor"],scope="synthetic")
    with pytest.raises(ValueError):
        seed_perspective(scene,p,**(kwargs|{"actor":"Mera"}))
    with pytest.raises(ValueError):
        seed_perspective(scene,p,**(kwargs|{"expected_world":"0"*64}))
    changed=copy.deepcopy(p)
    changed["packet"]["memories"][0]["text"]="Invented memory."
    changed["hash"]=digest(changed["packet"])
    with pytest.raises(ValueError):
        seed_perspective(scene,changed,**kwargs)
    assert not scene.history and not scene.character_data
    receipt=seed_perspective(scene,p,**kwargs)
    assert receipt["status"]=="detached_perspective_seeded"
    assert receipt["publication_allowed"] is False
    assert scene.character_data["Tarin"].is_player
    assert set(scene.character_data)=={"Tarin"}
    assert scene.start_ts==scene.ts==p["packet"]["minute"]*60
    saved=json.loads(scene.json)
    validate_saved_knowledge(saved)
    assert len(saved["history"])==1
    item=saved["history"][0]
    assert item["present"]==["Tarin"]
    assert item["message"]=="Personal recollection (not a new event): "+p["packet"]["memories"][0]["text"]
    assert item["knowledge"]["views"][0]["audience"]==["Tarin"]
    assert "FORMER_PLAYER_SECRET_289" not in scene.json
    assert "OTHER_ACTOR_SECRET_289" not in scene.json
    with pytest.raises(ValueError):
        seed_perspective(scene,p,**kwargs)
