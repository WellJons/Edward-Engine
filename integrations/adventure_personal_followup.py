"""Bridge reviewed published personal history to the next native world candidate.

Existing Talemate progression and Concordia private memory own development.
A same-minute private change is staged before the next genuine world
initiative, not displayed as a fabricated event. Ordinary world and
narrative review still required; no publication or automatic approval.
"""
import copy
from core.turns import digest
from integrations.adventure_talemate_checkpoint import validate_session,native_journal,match_journal_extension
from integrations.adventure_talemate_scene import source_entries
from integrations.adventure_talemate_progression import prepare,propose,stage_psychology
from integrations.adventure_turn_review import stage_world_turn

def source(pair,*,actor,source_ids,reviewer,scope):
    old=validate_session(pair)
    if scope!="synthetic" or not isinstance(source_ids,list) or not 1<=len(source_ids)<=16:
        raise ValueError("Explicit reviewed personal source required")
    if len(set(source_ids))!=len(source_ids) or any(type(i) is not int for i in source_ids):
        raise ValueError("Unique approved source IDs required")
    known={e["id"]:e for t in old["turns"] for e in source_entries(t["packet"])}
    if any(i not in known for i in source_ids):raise ValueError("Personal source absent from approved history")
    brief=prepare(old["world"],actor=actor,reviewed_hashes={i:digest(known[i]) for i in source_ids},
        reviewer=reviewer,scope=scope)
    if brief["packet"]["is_player"]:raise ValueError("No director-selected player psychology")
    p={"scope":scope,"pair":pair["sha256"],"brief":brief,"canonical":False,"publication_allowed":False}
    return {"packet":p,"hash":digest(p)}

def checked(pair,package):
    p=package["packet"];b=p["brief"]["packet"]
    expected=source(pair,actor=b["actor"],source_ids=[e["id"] for e in b["sources"]],
        reviewer=b["reviewer"],scope=b["scope"])
    if expected!=package:raise ValueError("Changed or stale personal source package")
    return p

async def suggest(pair,package,*,scene,scope):
    p=checked(pair,package)
    if scope!="synthetic":raise ValueError("Canonical development not enabled")
    return await propose(pair["packet"]["world"],p["brief"],scene=scene,scope=scope)

def followup(pair,package,proposal,*,uid,source_id,reviewer,attest,scope,factory=None):
    """Stage private reviewed development and one actual native initiative.

    If the prior episode is at a player decision, refuse. The normal
    candidate is bound to the original pair, not the intermediate fork.
    """
    from integrations.adventure_agenda import stage_next
    from integrations.adventure_emotions import current_developments
    from integrations.adventure_checkpoint import restore
    from scripts.native_session_rehearsal import close,factory as fixture_factory
    from concordia.components.agent.memory import DEFAULT_MEMORY_COMPONENT_KEY
    if scope!="synthetic" or attest is not True or not isinstance(reviewer,str) or not 15<=len(reviewer.strip())<=500:
        raise ValueError("Explicit independent personal development review required")
    b=checked(pair,package)["brief"]
    old=validate_session(pair)
    if old["turns"][-1]["packet"].get("boundary")!="continue_world":
        raise ValueError("A reviewed world continuation boundary is required")
    result=stage_psychology(old["world"],b,proposal,uid=uid,source_id=source_id,
        reviewer=reviewer,scope=scope,factory=factory)
    intermediate=result["packet"]["world"]
    previous,log=native_journal(old["world"]);now,updated=native_journal(intermediate)
    added=match_journal_extension(log,updated)
    if len(added)!=1 or added[0]["kind"]!="psychology_review" or now["minute"]!=previous["minute"]:
        raise ValueError("Unexpected private development side effects")
    for k in ("physical","resources","routes","notices","macro"):
        if previous[k]!=now[k]:raise ValueError("Private development changed unrelated world state")
    staged=stage_next(intermediate,boundary="continue_world",reviewer=reviewer,scope=scope,factory=factory)["packet"]
    if staged.get("kind")=="local_initiative":raw=staged["result"]["candidate"]
    elif staged.get("kind")=="commander_initiative":raw=staged["result"]["packet"]["candidate"]
    else:raise ValueError("Next specialized agenda work needs separate review")
    world=raw["packet"]["world"]
    candidate=stage_world_turn(world,base=pair,scope=scope)
    _,final_log=native_journal(world)
    if added[0] not in match_journal_extension(log,final_log):
        raise ValueError("Next native step lost reviewed private development receipt")
    # Verify original native memory persists across actual subsequent step,
    # including a cold/warm lifecycle transition if it occurred.
    session=restore(copy.deepcopy(world),factory=factory or (lambda:fixture_factory([])),scope=scope)
    try:
        sim=session[0];actor=b["packet"]["actor"];live=sim.roster.get_live_entity(actor)
        if live is None:
            from examples.adventure.world_ledger import NpcTier
            live=sim.roster.rehydrate_from_cold(actor,target_tier=NpcTier.WARM)
        receipt=result["packet"]["development"]
        import json
        expected={"topic":receipt["topic"],"source_id":receipt["source_id"],"interpretation":receipt["interpretation"]}
        from integrations.adventure_emotions import DEVELOPMENT_TAG
        if not any(json.loads(x[len(DEVELOPMENT_TAG):])==expected for x in current_developments(live.get_component(DEFAULT_MEMORY_COMPONENT_KEY))):
            raise ValueError("Next step lost native personal memory")
    finally:close(session)
    p={"scope":scope,"base":pair["sha256"],"source":package["hash"],"proposal":proposal["hash"],
       "development":result,"candidate":candidate,"status":"candidate_needs_director_review",
       "canonical":False,"publication_allowed":False}
    return {"packet":p,"hash":digest(p)}
