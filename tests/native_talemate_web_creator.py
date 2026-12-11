"""Native unified creator orchestration from an actual published fixture."""
import json
import os
from pathlib import Path
import copy
import pytest
from talemate.instance import get_agent
from talemate.agents.creator.character import CharacterGenerationResult
from integrations.adventure_talemate_creator import prepare,propose,FIELDS

@pytest.mark.asyncio
async def test_native_unified_creation_is_private_and_complete(scene,monkeypatch):
    pair=json.loads(Path(os.environ["EDWARD_SESSION_OUTPUT"]).read_text(encoding="utf-8"))
    before=copy.deepcopy(pair)
    e=pair["packet"]["turns"][-1]["packet"]["consequences"][0]
    brief=prepare(pair,location="river_station",role="A local independent ferry worker.",
                  source_ids=[e["id"]],reviewer="fixture director",scope="synthetic")
    scene.knowledge_eligibility="perception"
    creator=get_agent("creator");calls=[]
    profile={"name":"Ivena","description":"A wiry woman with a weathered coat and a deliberate gaze.",
        "attributes":{"age":"38 years","height":"169 cm","occupation":"Ferry rope repairer",
            "goal":"Save enough to reopen a family workshop.","temperament":"Patient with tools, abrupt with promises.",
            "fear_of_loss":"Her family's workshop.","moral_boundary":"Will not endanger passengers for payment.",
            "formative_memory":"Learned rope repair from a relative.","secret":"Hides a private debt.",
            "wound":"Shame at a failed apprenticeship.","limits":"Ordinary craft; no extraordinary abilities.",
            "relationships":"An unnamed relative taught her the craft."},
        "dialogue_instructions":"Short practical sentences, dry humor and no grand speeches.",
        "example_dialogue":["Ivena: A knot is cheaper than a funeral.","Ivena: Pay when the work is finished."]}
    async def unified(request):
        calls.append(request)
        assert request.unified is True and request.fill_misses is False
        assert {x["attribute"] for x in request.attribute_instructions}==set(FIELDS)
        assert "REMOTE_PRIVATE_SESSION_478" not in request.content
        assert e["text"] in request.content
        return CharacterGenerationResult(**profile)
    monkeypatch.setattr(creator,"generate_character_unified",unified)
    result=await propose(pair,brief,scene=scene,scope="synthetic")
    assert len(calls)==1 and result["packet"]["profile"]==profile
    assert not result["packet"]["publication_allowed"] and pair==before
    assert not scene.history and not scene.character_data
    bad=copy.deepcopy(profile);bad["name"]="Tarin"
    async def collision(request):return CharacterGenerationResult(**bad)
    monkeypatch.setattr(creator,"generate_character_unified",collision)
    with pytest.raises(ValueError):await propose(pair,brief,scene=scene,scope="synthetic")
    Path(os.environ["EDWARD_CREATOR_OUT"]).write_text(json.dumps({"brief":brief,"proposal":result}),encoding="utf-8")
