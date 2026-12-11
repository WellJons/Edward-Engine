"""Use original Talemate Character Creator for private, reviewed Adventure NPCs.

Talemate owns generation only. Adventure's native RosterManager owns the NPC,
Sub-Minds, identity, lifecycle and restore. No second AI actor or automatic
canon insertion. This module is safe to import in either pinned environment.
"""
from __future__ import annotations

import copy
import re
from core.turns import digest
from integrations.adventure_talemate_checkpoint import native_journal
from integrations.adventure_talemate_scene import _entry

_ALLOWED_SOURCE = {"scene_resolution", "npc_resolution", "offscreen_resolution", "arrival"}
_ATTR_GOAL = "goal"
_MEMORY = re.compile(r"(?:formative_)?memor(?:y|ies)_?([1-9][0-9]?)$")


def _seal(payload):
    item = copy.deepcopy(payload)
    return {"packet": item, "hash": digest(item)}


def _text(value, limit, minimum=1):
    return isinstance(value, str) and minimum <= len(value.strip()) <= limit and value == value.strip()


def prepare(world, *, source_id, source_hash, reviewer, scope, preferred_name=""):
    """Provide one already retained event, no hidden journal or NPC dossier."""
    from integrations.adventure_turn_review import _native_ledger, model_profile
    if (scope != "synthetic" or type(source_id) is not int or source_id <= 0
        or not _text(source_hash, 64) or not re.fullmatch(r"[a-f0-9]{64}", source_hash)
        or not _text(reviewer, 500, minimum=10)
        or not isinstance(preferred_name,str)
        or preferred_name and not _text(preferred_name,120)):
        raise ValueError("An exact independently reviewed debut origin is required")
    packet, log = native_journal(world)
    if model_profile(packet) != {"mode": "fixture"}:
        raise ValueError("Only fixture world origin may be used for native generation")
    source = [_entry(e) for e in log if e["id"] == source_id]
    if (len(source) != 1 or source[0]["kind"] not in _ALLOWED_SOURCE
        or digest(source[0]) != source_hash or len(source[0]["text"]) > 2500):
        raise ValueError("New NPC requires one exact retained causal world event")
    ledger = _native_ledger(packet)
    if source[0]["location_id"] not in ledger["locations"]:
        raise ValueError("Native origin must already be a real world location")
    names = sorted([*ledger["npcs"], packet["player"]])
    if preferred_name and preferred_name.casefold() in {x.casefold() for x in names}:
        raise ValueError("Native requested identity already exists")
    return _seal({"scope": scope, "world": world["sha256"],
                  "source": source[0], "location_id": source[0]["location_id"],
                  "existing_names": names, "preferred_name": preferred_name,
                  "reviewer": reviewer,
                  "status": "generation_brief", "publication_allowed": False})


def _check_brief(world, brief):
    if (not isinstance(brief, dict) or set(brief) != {"packet", "hash"}
        or not isinstance(brief["packet"], dict)):
        raise ValueError("Invalid native debut brief")
    p = brief["packet"]
    expected = prepare(world, source_id=p["source"]["id"],
                       source_hash=digest(p["source"]),
                       reviewer=p["reviewer"], scope=p["scope"],
                       preferred_name=p.get("preferred_name", ""))
    if expected != brief:
        raise ValueError("Native NPC brief changed or world is stale")
    return p


def _validated_native(result):
    """Require the actual upstream CharacterGenerationResult, not arbitrary JSON."""
    from talemate.agents.creator.character import CharacterGenerationResult
    if not isinstance(result, CharacterGenerationResult):
        raise ValueError("Expected original Talemate character-generation result")
    value = result.model_dump(mode="json")
    if (set(value) != {"name", "description", "attributes",
                       "dialogue_instructions", "example_dialogue"}
        or not _text(value["name"], 120)
        or not _text(value["description"], 1500, minimum=15)
        or not _text(value["dialogue_instructions"], 1200, minimum=5)
        or not isinstance(value["attributes"], dict)
        or not 1 <= len(value["attributes"]) <= 12
        or any(not _text(k, 80) or not _text(v, 1200)
               for k, v in value["attributes"].items())
        or value["example_dialogue"] is not None
        and (not isinstance(value["example_dialogue"], list)
             or len(value["example_dialogue"]) > 4
             or any(not _text(v, 400) for v in value["example_dialogue"]))):
        raise ValueError("Incomplete, oversized or malformed native character result")
    attrs = {k.lower().strip().replace("-", "_").replace(" ", "_"): v
             for k, v in value["attributes"].items()}
    if len(attrs) != len(value["attributes"]) or not _text(attrs.get(_ATTR_GOAL), 1000):
        raise ValueError("Talemate candidate needs a distinct concrete personal goal")
    memories = [v for k, v in sorted(attrs.items()) if _MEMORY.fullmatch(k)]
    if not 1 <= len(memories) <= 8:
        raise ValueError("Talemate candidate needs firsthand formative memories")
    return value


async def propose(world, brief, *, scene, scope):
    """Invoke native Talemate generation in an empty, unshared creator scene."""
    from talemate.tale_mate import Scene
    from talemate.instance import get_agent
    from talemate.agents.creator.character import CharacterGenerationRequest
    if scope != "synthetic":
        raise ValueError("Live automatic creation is not qualified")
    p = _check_brief(world, brief)
    if (not isinstance(scene, Scene) or scene.history or scene.archived_history
        or scene.layered_history or scene.shared_context or scene.agent_settings_link
        or scene.world_state.suggestions or scene.character_data
        or list(scene.characters) or scene.knowledge_eligibility != "perception"):
        raise ValueError("Expected empty private native Talemate generation scene")
    creator = get_agent("creator")
    if creator.scene is not scene:
        raise ValueError("Talemate creator must be attached to private scene")
    scene._agent_settings_opted_out = True
    content = (
        "NONCANONICAL reviewed origin for a possible NEW individual. "
        "Only this event is evidence, not another character's hidden dossier: "
        +p["source"]["text"][:2500] + "\n"
        +"The established location ID is "+p["location_id"]+". "
        +("The resolved native scene specifically requests a newcomer named "
          +p["preferred_name"]+"; retain this exact name. "
          if p["preferred_name"] else "")
        +"Existing names that must NOT be reused: "+", ".join(p["existing_names"][:100])+". "
        +"Generate an individual with a distinct concrete, feasible personal goal, "
         "temperament, vulnerability, voice, and formative memories. "
         "Attributes must include keys goal, memory_1, memory_2; "
         "optional secret and wound describe the character's own inner life, "
         "NOT established facts about other people or the player. "
         "Never generate supernatural power, authority, wealth, verified lineage, "
         "new political territory, changes to world history, or actions for the player. "
         "This is a private suggestion, not an actual arrival or a canon event.")
    request = CharacterGenerationRequest(
        aspects=["name", "description", "attributes", "dialogue_instructions",
                 "example_dialogue"], name=p["preferred_name"], content=content, content_role="text",
        unified=True, consolidate=["name", "description", "attributes",
                                   "dialogue_instructions", "example_dialogue"],
        fill_misses=True, max_attributes=10, max_examples=3,
        attribute_instructions=[
            {"attribute": "goal", "instructions": "A specific feasible personal objective, not the player's goal."},
            {"attribute": "memory_1", "instructions": "One first-person formative memory; do not establish another NPC's secrets."},
            {"attribute": "memory_2", "instructions": "A different personal memory that affects this person's behavior."},
            {"attribute": "secret", "instructions": "Private concern, not proof of unknown world history."},
            {"attribute": "wound", "instructions": "A concrete fear or failure that can shape future choices."},
        ])
    result = await creator.generate_character_aspects(request)
    native = _validated_native(result)
    if p["preferred_name"] and native["name"]!=p["preferred_name"]:
        raise ValueError("Native character generation changed original requested name")
    if native["name"].casefold() in {n.casefold() for n in p["existing_names"]}:
        raise ValueError("Generated actor collides with existing world identity")
    if (scene.history or scene.archived_history or scene.layered_history
        or scene.shared_context or scene.character_data or list(scene.characters)):
        raise ValueError("Native creation mutated the isolated world scene")
    return _seal({"scope": scope, "brief_hash": brief["hash"], "native": native,
                  "status": "proposal_only", "world_changed": False,
                  "publication_allowed": False})


def project_profile(brief, proposal, *, tier, relationships=None, faction=""):
    """Translate only returned native fields; caller cannot fabricate a profile.

    The private native model still only proposes memories and a goal. The
    trusted reviewer must independently check semantic world consistency
    before passing this profile to native Adventure roster stage.
    """
    if not isinstance(brief, dict) or not isinstance(proposal, dict):
        raise ValueError("Expected sealed source and proposal")
    p = brief["packet"]
    q = proposal.get("packet")
    if (digest(p) != brief.get("hash") or not isinstance(q, dict)
        or digest(q) != proposal.get("hash") or
        set(q) != {"scope", "brief_hash", "native", "status",
                   "world_changed", "publication_allowed"}
        or q["status"] != "proposal_only" or q["scope"] != "synthetic"
        or p["scope"] != q["scope"] or q["brief_hash"] != brief["hash"]
        or q["world_changed"] is not False or q["publication_allowed"] is not False
        or tier not in ("hot", "warm", "cold")):
        raise ValueError("Changed or unsupported native character proposal")
    native = q["native"]
    if not isinstance(native, dict):
        raise ValueError("Invalid native character fields")
    # JSON-only post-boundary verification: originating Talemate result was
    # type-checked by _validated_native in the private Talemate process.
    if (set(native) != {"name", "description", "attributes",
                        "dialogue_instructions", "example_dialogue"}
        or not _text(native["name"], 120)
        or not _text(native["description"], 1500, minimum=15)
        or not _text(native["dialogue_instructions"], 1200, minimum=5)
        or not isinstance(native["attributes"], dict)
        or not 1 <= len(native["attributes"]) <= 12
        or any(not _text(k, 80) or not _text(v, 1200)
               for k,v in native["attributes"].items())):
        raise ValueError("Malformed generated character projection")
    a = {k.casefold().replace("-", "_").replace(" ", "_"): v
         for k,v in native["attributes"].items()}
    if len(a) != len(native["attributes"]) or not _text(a.get("goal"), 1000):
        raise ValueError("Missing original native goal")
    memory = [v for k,v in sorted(a.items()) if _MEMORY.fullmatch(k)]
    if not 1 <= len(memory) <= 8:
        raise ValueError("Missing native formative memory")
    if (native["name"].casefold() in {x.casefold() for x in p["existing_names"]}
        or (p.get("preferred_name") and native["name"]!=p["preferred_name"])
        or relationships is not None and not isinstance(relationships, dict)
        or not isinstance(faction, str)):
        raise ValueError("Existing identity, relationship or faction mismatch")
    from integrations.adventure_npc_debut import validate_profile
    return validate_profile({
        "name": native["name"], "role_summary": native["description"],
        "goal": a["goal"], "traits": native["dialogue_instructions"],
        "location_id": p["location_id"], "tier": tier,
        "relationships": copy.deepcopy(relationships or {}),
        "formative_memories": memory, "faction": faction,
        "secret": a.get("secret", ""), "wound": a.get("wound", "")})


def stage(world, brief, proposal, *, tier, reviewer, scope, relationships=None,
          faction="", factory=None):
    """Send reviewed Talemate data into existing Adventure-native debut."""
    from integrations.adventure_npc_debut import stage as stage_native_debut
    if scope != "synthetic" or not _text(reviewer, 500, minimum=10):
        raise ValueError("Independent source and character review required")
    p = _check_brief(world, brief)
    projected = project_profile(brief, proposal, tier=tier,
                                relationships=relationships, faction=faction)
    generated = stage_native_debut(
        world, source_id=p["source"]["id"],
        source_hash=digest(p["source"]), profile=projected,
        reviewer=reviewer, scope=scope, factory=factory)
    return _seal({"scope": scope, "world": world["sha256"],
                  "brief_hash": brief["hash"], "proposal_hash": proposal["hash"],
                  "candidate": generated, "status": "candidate_needs_director_review",
                  "publication_allowed": False})
