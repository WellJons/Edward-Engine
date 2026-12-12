"""Original Talemate character progression -> reviewed Adventure acquisition.

Private, synthetic-only integration. Native Talemate proposes changes in a
detached single-subject scene; Adventure remains authoritative for abilities,
costs, injuries and mortality. No new XP system or maximum power tier.
"""
from __future__ import annotations

import copy
import json
from core.turns import digest
from integrations.adventure_talemate_checkpoint import native_journal
from integrations.adventure_talemate_scene import _entry

def _seal(p):
    p=copy.deepcopy(p)
    return {"packet":p,"hash":digest(p)}

def _text(x,n):
    return isinstance(x,str) and 0<len(x.strip())<=n

def prepare(world,*,actor,reviewed_hashes,reviewer,scope):
    """Trusted reviewer confirms personally experienced, exact retained events.

    Actor identity on a journal entry alone is not proof of knowledge.
    Never pass global journal, another actor's private profile, or raw
    player intent as proof of an acquired ability.
    """
    if (scope!="synthetic" or not _text(actor,256) or not _text(reviewer,256)
        or not isinstance(reviewed_hashes,dict) or not 1<=len(reviewed_hashes)<=16
        or any(type(i) is not int or not isinstance(v,str) for i,v in reviewed_hashes.items())):
        raise ValueError("Explicit private source review required")
    w,log=native_journal(world)
    from integrations.adventure_turn_review import _native_ledger
    native=_native_ledger(w)
    physical=w.get("physical") or {"profiles":{},"deaths":[],"injuries":[]}
    npc=native["npcs"].get(actor)
    is_player=actor==w["player"]
    if (any(d["actor"]==actor for d in physical["deaths"])
        or (is_player and actor not in physical["profiles"])
        or (not is_player and (npc is None or npc.get("name")!=actor
            or npc.get("tier") not in ("hot","warm","cold")))):
        raise ValueError("Expected living established actor")
    identity={k:copy.deepcopy(npc[k]) for k in ("role_summary","goal","traits","relationships","wound","secret")} if npc else {}
    facts=native["world_facts"]
    prior={}
    for raw in log:
        if raw["kind"]!="psychology_review" or raw["actor"]!=actor:
            continue
        r=json.loads(raw["text"])
        if r["actor"]!=actor:
            raise ValueError("Personal review actor mismatch")
        key="edward.psychology."+digest({"actor":actor,"topic":r["topic"],"source":r["source_id"]})
        if facts.get(key)!=digest(r):
            raise ValueError("Unverified personal development receipt")
        item={k:r[k] for k in ("topic","source_id","interpretation")}
        if r["topic"] not in prior or prior[r["topic"]]["source_id"]<r["source_id"]:
            prior[r["topic"]]=item
    prior=sorted(prior.values(),key=lambda x:x["source_id"],reverse=True)[:4]
    sources=[]
    for raw in log:
        if raw["id"] not in reviewed_hashes:
            continue
        e=_entry(raw)
        allowed="scene_resolution" if actor==w["player"] else "npc_resolution"
        # An independently resolved remote NPC consequence is personally
        # experienced by its OWN actor. It is not a witnessed event for
        # everybody else and must never become player knowledge by proximity.
        personal=(e["actor"]==actor and
            (e["kind"]==allowed or (not is_player and e["kind"]=="offscreen_resolution")))
        if not is_player and e["kind"]=="offscreen_address":
            from integrations.adventure_offscreen_development import dialogue_participants
            personal=actor in dialogue_participants(e)
        if not personal and not is_player and e["kind"] in ("scene_resolution","npc_resolution","revelation"):
            # Exact existing reviewed witness receipt, not co-location or
            # inferred global knowledge. Reviewer rationale stays private.
            witnesses=[json.loads(r["text"]) for r in log
                if r["kind"]=="salience_review" and r["actor"]==actor]
            personal=any(r["viewer"]==actor and r["source_id"]==e["id"]
                and r["source_hash"]==digest(e) for r in witnesses)
        if not personal or digest(e)!=reviewed_hashes[e["id"]]:
            raise ValueError("Progression source not an exact reviewed personal consequence")
        sources.append(e)
    if {e["id"] for e in sources}!=set(reviewed_hashes):
        raise ValueError("Progression source not retained")
    own=physical["profiles"].get(actor,{}).get("abilities",{})
    known={k:{"status":v["status"],"limits":v["limits"]} for k,v in own.items()
           if v["status"] in ("established","conditional")}
    conditions=[{k:i[k] for k in ("description","kind","blocks","lost_parts")}
        for i in physical["injuries"] if i["actor"]==actor and i["recovered"] is None]
    return _seal({"scope":scope,"world":world["sha256"],"minute":w["minute"],
        "actor":actor,"is_player":actor==w["player"],"sources":sources,
        "abilities":known,"own_conditions":conditions,"own_identity":identity,
        "prior_development":prior,"reviewer":reviewer})

def _check_brief(world,brief):
    p=brief["packet"]
    expected=prepare(world,actor=p["actor"],reviewed_hashes={e["id"]:digest(e) for e in p["sources"]},
        reviewer=p["reviewer"],scope=p["scope"])
    if expected!=brief:
        raise ValueError("Changed progression source or world")
    return p

def _calls(raw):
    from talemate.game.focal.schema import Call
    if not isinstance(raw,list) or len(raw)>5:
        raise ValueError("Bounded native progression proposals required")
    result=[]
    seen=set()
    for c in raw:
        if not isinstance(c,Call):
            raise ValueError("Expected original Talemate Call")
        if (not _text(c.uid,256) or c.uid in seen or not c.called or c.error or c.skipped_reason
            or c.subcalls or c.name not in ("add_attribute","update_attribute","remove_attribute","update_description")):
            raise ValueError("Invalid completed native progression call")
        if c.name=="update_description":
            if set(c.arguments)-{"instructions"}:
                raise ValueError("Invalid description proposal arguments")
        elif (not _text(c.arguments.get("name"),256) or
            set(c.arguments)-{"name","instructions","reason"}):
            raise ValueError("Invalid attribute proposal arguments")
        if c.name=="remove_attribute":
            if c.result is not None:
                raise ValueError("Removal proposal must have no replacement")
        elif not _text(c.result,4000):
            raise ValueError("Expected bounded textual development")
        seen.add(c.uid)
        result.append(c.model_dump(mode="json"))
    return result

async def propose(world,brief,*,scene,scope):
    """Invoke original determine_character_development and suggestion storage.

    The host owns the detached private process and local provider. No
    shared Astra bridge or live scene; native suggestions may emit events
    to the editor, so this must not be a connected player scene.
    """
    from talemate.tale_mate import Scene
    from talemate.character import Character
    from talemate.instance import get_agent
    from talemate.scene_message import NarratorMessage
    from talemate.knowledge.perspectives import set_source_perspectives
    if scope!="synthetic":
        raise ValueError("Canonical progression not enabled")
    p=_check_brief(world,brief)
    if (not isinstance(scene,Scene) or scene.history or scene.archived_history or scene.layered_history
        or scene.shared_context or scene.agent_settings_link or scene.world_state.suggestions
        or scene.character_data or list(scene.characters) or scene.knowledge_eligibility!="perception"):
        raise ValueError("Expected fresh isolated private Talemate scene")
    agent=get_agent("world_state")
    creator=get_agent("creator")
    if agent.scene is not scene or creator.scene is not scene:
        raise ValueError("Native progression agents not attached to isolated scene")
    scene._agent_settings_opted_out=True
    character=Character(name=p["actor"],is_player=p["is_player"],
        base_attributes={"ability: "+k:v["status"]+"; "+v["limits"] for k,v in p["abilities"].items()}
            | {"own "+k:(v if isinstance(v,str) else json.dumps(v,ensure_ascii=False))
                for k,v in p["own_identity"].items() if v}
            | {x["topic"]:x["interpretation"] for x in p["prior_development"]})
    scene.character_data={character.name:character}
    for e in p["sources"]:
        msg=NarratorMessage(message=e["text"],source="edward-progression",
            present=[character.name],meta={"edward_progression_source":digest(e)})
        scene.insert_message_at(len(scene.history),msg)
        set_source_perspectives(scene,"message",msg.id,
            [{"audience":[character.name],"status":"ready","text":e["text"]}])
    before=character.model_dump(mode="json")
    instructions=("Use only the supplied personally experienced consequences and own known capabilities. "
        "Propose only earned development; no change is valid if nothing changed. "
        "Personality, beliefs and relationships can develop; do not assume hidden facts. "
        "For durable NPC development, use a named add_attribute or update_attribute with "
        "prefix belief:, relationship: or commitment: and a specific subject. "
        "Describe the NPC\'s own interpretation, not a new external fact or another mind. "
        "An offscreen_address source records actual spoken words, not their truth, assent, "
        "the listener's reply or a completed promise. A speaker and a listener may interpret "
        "the same utterance differently; no forced emotion or relationship change. "
        "For a potential new ability use add_attribute with name 'ability: NAME' and describe "
        "what changed, its limits and causal basis. Existing power has no arbitrary level cap, "
        "but extraordinary transformations require explicit evidence and do not imply immortality. "
        "Never declare an ability acquired, remove injury or grant resources. "
        "All changes remain proposals pending independent world review. "
        "Current own physical conditions: "+__import__("json").dumps(p["own_conditions"],ensure_ascii=False))
    native=await agent.determine_character_development(character,instructions=instructions)
    calls=_calls(native)
    if character.model_dump(mode="json")!=before:
        raise ValueError("Native progression modified the isolated subject during proposal")
    await agent.character_progression_process_calls(character,native,as_suggestions=True)
    if character.model_dump(mode="json")!=before:
        raise ValueError("Native suggestion unexpectedly modified subject")
    groups=scene.world_state.suggestions
    if calls:
        if (len(groups)!=1 or groups[0].name!=p["actor"] or groups[0].type!="character"
            or _calls(groups[0].proposals)!=calls):
            raise ValueError("Native suggestion storage differs from reviewed proposal")
    elif groups:
        raise ValueError("Empty progression created a suggestion")
    return _seal({"scope":scope,"status":"proposal_only","brief_hash":brief["hash"],
        "actor":p["actor"],"calls":calls,"world_changed":False,"publication_allowed":False})

def stage_ability(world,brief,proposal,*,uid,profile,basis,source_id,reviewer,practice=None,
                  scope,factory=None):
    """Explicit independent review of one proposal on a restored native fork.

    The proposal cannot supply costs, restrictions, source, permission or
    authority. Existing review_advancement validates causal practice and
    acquisition, rejects overwrites/death, persists the native receipt.
    No publication; other profile proposals remain private suggestions.
    """
    from integrations.adventure_checkpoint import restore
    from integrations.adventure_turn_review import model_profile
    from scripts.native_session_rehearsal import snapshot,close,factory as fixture_factory
    if scope!="synthetic" or not _text(reviewer,80):
        raise ValueError("Explicit independent synthetic review required")
    b=_check_brief(world,brief)
    p=proposal["packet"]
    if (digest(p)!=proposal.get("hash") or set(p)!={"scope","status","brief_hash","actor","calls",
        "world_changed","publication_allowed"} or p["scope"]!=scope or p["status"]!="proposal_only"
        or p["brief_hash"]!=brief["hash"] or p["actor"]!=b["actor"]
        or p["world_changed"] is not False or p["publication_allowed"] is not False
        or not isinstance(p["calls"],list) or not 1<=len(p["calls"])<=5):
        raise ValueError("Expected exact private progression proposal")
    choices=[c for c in p["calls"] if c.get("uid")==uid]
    if len(choices)!=1:
        raise ValueError("Expected one native proposal")
    c=choices[0]
    name=c.get("arguments",{}).get("name","")
    if (c.get("name")!="add_attribute" or c.get("called") is not True
        or c.get("error") or c.get("skipped_reason") or c.get("subcalls")
        or not isinstance(name,str) or not name.startswith("ability: ")
        or not _text(name[9:],160) or not _text(c.get("result"),4000)):
        raise ValueError("Only a proposed new ability can enter physical review")
    source=next((e for e in b["sources"] if e["id"]==source_id),None)
    if (source is None or type(source_id) is not int or source["actor"]!=b["actor"]
        or source["kind"]!=("scene_resolution" if b["is_player"] else "npc_resolution")
        or b["actor"] not in (world["packet"].get("physical") or {}).get("profiles",{})):
        raise ValueError("Acquisition requires actual reviewed own consequence and physical profile")
    if not isinstance(profile,dict) or "source" in profile:
        raise ValueError("Director must provide explicit physical profile; source is derived")
    if model_profile(world["packet"])!={"mode":"fixture"}:
        raise ValueError("Only fixture world forks are qualified")
    ability=name[9:]
    if ability!=ability.strip():
        raise ValueError("Exact ability name required")
    # Keep the actual physical source and the selected proposal bound in
    # the acquisition receipt. A model's prose is not an authoritative profile.
    ref="native-progression:"+digest(source)+":"+proposal["hash"]
    record=copy.deepcopy(profile)|{"source":ref}
    ident="integration-test-progression-"+digest({"brief":brief["hash"],"uid":uid})[:30]
    session=restore(copy.deepcopy(world),factory=factory or (lambda:fixture_factory([])),scope=scope)
    try:
        physical=session[2].physical
        acquired=physical.review_advancement(id=ident,actor=b["actor"],ability=ability,
            profile=record,basis=basis,practice=practice,
            evidence=reviewer+"; proposal:"+proposal["hash"],)
        candidate=snapshot(session)
        return _seal({"scope":scope,"status":"candidate_needs_director_review",
            "base":world["sha256"],"proposal":proposal["hash"],"acquisition":acquired,
            "world":candidate,"publication_allowed":False})
    finally:
        close(session)


def stage_psychology(world,brief,proposal,*,uid,source_id,reviewer,scope,factory=None):
    """Review one earned NPC belief, relationship or commitment as private memory.

    Uses original native memory; does not rewrite temperament, objective world
    facts, physical state, other characters, or the player's decisions.
    The existing Talemate suggestion and exact personal source are required.
    The independent reviewer must establish that the specific interpretation
    is earned and consistent with the actor's prior history. No model is
    entitled to approve its own proposed psychology.
    """
    import json
    from integrations.adventure_checkpoint import restore
    from integrations.adventure_turn_review import model_profile
    from integrations.adventure_emotions import DEVELOPMENT_TAG,current_developments
    from integrations.adventure_physical import deceased
    from scripts.native_session_rehearsal import snapshot,close,factory as fixture_factory
    from concordia.components.agent.memory import DEFAULT_MEMORY_COMPONENT_KEY
    from examples.adventure import roster_manager
    if scope!="synthetic" or not _text(reviewer,500):
        raise ValueError("Explicit independent synthetic psychology review required")
    b=_check_brief(world,brief)
    if b["is_player"]:
        raise ValueError("Never choose the player's beliefs or commitments")
    p=proposal["packet"]
    if (digest(p)!=proposal.get("hash") or set(p)!={"scope","status","brief_hash","actor","calls",
        "world_changed","publication_allowed"} or p["scope"]!=scope or p["status"]!="proposal_only"
        or p["brief_hash"]!=brief["hash"] or p["actor"]!=b["actor"]
        or p["world_changed"] is not False or p["publication_allowed"] is not False
        or not isinstance(p["calls"],list) or not 1<=len(p["calls"])<=5):
        raise ValueError("Expected exact private progression proposal")
    choices=[c for c in p["calls"] if c.get("uid")==uid]
    if len(choices)!=1:
        raise ValueError("Expected one native proposal")
    c=choices[0]
    name=c.get("arguments",{}).get("name","")
    prefix,sep,subject=name.partition(": ") if isinstance(name,str) else ("","","")
    if (c.get("name") not in ("add_attribute","update_attribute")
        or c.get("called") is not True or c.get("error") or c.get("skipped_reason")
        or c.get("subcalls") or prefix not in ("belief","relationship","commitment")
        or not sep or not _text(subject,120) or subject!=subject.strip()
        or not _text(c.get("result"),1200)):
        raise ValueError("Only bounded personal psychological interpretations are supported")
    source=next((e for e in b["sources"] if e["id"]==source_id),None)
    if source is None or type(source_id) is not int:
        raise ValueError("Development requires actual reviewed personal consequence")
    if model_profile(world["packet"])!={"mode":"fixture"}:
        raise ValueError("Only fixture world forks are qualified")
    actor=b["actor"]
    topic=prefix+": "+subject.casefold()
    key="edward.psychology."+digest({"actor":actor,"topic":topic,"source":source_id})
    session=restore(copy.deepcopy(world),factory=factory or (lambda:fixture_factory([])),scope=scope)
    try:
        sim=session[0]
        w=sim.ledger
        with w.lock:
            npc=w.get_npc(actor)
            live=sim.roster.get_live_entity(actor)
            if npc is None or live is None or deceased(w,actor):
                raise ValueError("Expected living active native NPC")
            facts=w.to_dict()["world_facts"]
            if key in facts:
                raise ValueError("Personal consequence already reviewed for this topic")
            memory=live.get_component(DEFAULT_MEMORY_COMPONENT_KEY)
            # Do not let an old review overwrite a newer interpretation.
            for raw in current_developments(memory):
                prior=json.loads(raw[len(DEVELOPMENT_TAG):])
                if prior["topic"]==topic and prior["source_id"]>=source_id:
                    raise ValueError("Personal development is not causally newer")
            item={"topic":topic,"source_id":source_id,"interpretation":c["result"]}
            text=DEVELOPMENT_TAG+json.dumps(item,ensure_ascii=False,sort_keys=True)
            roster_manager.add_memory_direct(live,text)
            memory.update()
            if text not in current_developments(memory):
                raise RuntimeError("Native personal memory did not retain development")
            receipt={"actor":actor,"topic":topic,"source_id":source_id,
                "source_hash":digest(source),"proposal_hash":proposal["hash"],"uid":uid,
                "minute":w.clock_minutes,"interpretation":c["result"],"reviewer":reviewer}
            w.set_world_fact(key,digest(receipt))
            w.append_narrative_entry(kind="psychology_review",actor=actor,
                text=json.dumps(receipt,sort_keys=True,ensure_ascii=False),location_id=npc.location_id)
        return _seal({"scope":scope,"status":"candidate_needs_director_review",
            "base":world["sha256"],"proposal":proposal["hash"],"development":receipt,
            "world":snapshot(session),"publication_allowed":False})
    finally:
        close(session)
