"""Reviewed zero-time native preparation before the next ordinary turn.

The actual creator/progression adapters own roster and memory writes on
a disposable fork. This envelope does not publish a separate scene or
give the player knowledge. Only exact, independently staged preparations
may be carried by a normal candidate. Structural checks are not a proof
of the semantic review or of arbitrary re-sealed agent internals.
"""
import json
from core.turns import digest
from integrations.adventure_talemate_checkpoint import validate_session,native_journal,match_journal_extension
from integrations.adventure_turn_review import _native_ledger,model_profile

KINDS={"creation":"npc_creation_review","psychology":"psychology_review"}

def seal(p):
    return {"packet":p,"hash":digest(p)}

def checked(value):
    if not isinstance(value,dict) or set(value)!={"packet","hash"} or digest(value["packet"])!=value["hash"]:
        raise ValueError("Changed native preparation")
    return value["packet"]

def validate(pair,record):
    p=checked(record)
    if set(p)!={"scope","pair","kind","brief","proposal","staged","decision"} or p["scope"]!="synthetic" or p["pair"]!=pair["sha256"] or p["kind"] not in KINDS:
        raise ValueError("Preparation belongs to another approved head")
    old=validate_session(pair)["world"];before,log=native_journal(old)
    s=checked(p["staged"]);b=checked(p["brief"]);proposal=checked(p["proposal"]);d=p["decision"]
    if (model_profile(before)!={"mode":"fixture"} or s["scope"]!="synthetic"
        or s["base"]!=old["sha256"] or s["proposal"]!=p["proposal"]["hash"]
        or s["status"]!="candidate_needs_director_review" or s["publication_allowed"] is not False
        or proposal["status"]!="proposal_only" or proposal["world_changed"] is not False
        or proposal["publication_allowed"] is not False or d["attest"] is not True
        or not isinstance(d["reviewer"],str) or not 15<=len(d["reviewer"].strip())<=500):
        raise ValueError("Exact independently reviewed fixture preparation required")
    new,after_log=native_journal(s["world"])
    if model_profile(new)!=model_profile(before) or new["player"]!=before["player"]:
        raise ValueError("Preparation changed world identity")
    for field in ("physical","resources","minute","routes","notices","macro","journeys","couriers"):
        if new[field]!=before[field]:raise ValueError("Preparation changed unrelated world state: "+field)
    old_ledger,new_ledger=_native_ledger(before),_native_ledger(new)
    added=match_journal_extension(log,after_log)
    if len(added)!=1 or added[0]["kind"]!=KINDS[p["kind"]]:
        raise ValueError("Preparation must add one private native receipt")
    if p["kind"]=="creation":
        from integrations.adventure_talemate_creator import _brief,_profile
        if set(d)!={"attest","reviewer"}:raise ValueError("Invalid creation decision")
        _brief(pair,p["brief"])
        profile=_profile(proposal["profile"],b["existing_names"])
        name=profile["name"];r=s["receipt"]
        expected={"name":name,"location":b["location"],"brief":p["brief"]["hash"],
            "proposal":p["proposal"]["hash"],"profile":digest(profile),"minute":before["minute"],"reviewer":d["reviewer"]}
        if proposal["brief"]!=p["brief"]["hash"] or s["brief"]!=p["brief"]["hash"] or r!=expected:
            raise ValueError("Creation receipt differs from exact profile")
        if set(new_ledger["npcs"])!=set(old_ledger["npcs"])|{name} or name in old_ledger["npcs"]:
            raise ValueError("Expected one new native NPC")
        if any(new_ledger["npcs"][n]!=v for n,v in old_ledger["npcs"].items()):
            raise ValueError("Creation rewrote an existing NPC")
        npc=new_ledger["npcs"][name]
        if npc["tier"]!="cold" or npc["location_id"]!=b["location"] or npc["goal"]!=profile["attributes"]["goal"] or not npc["sub_minds"]:
            raise ValueError("Native cold identity differs")
        key="edward.creation."+digest({"name":name.casefold()})
    else:
        from integrations.adventure_personal_followup import source
        exact=source(pair,actor=b["actor"],source_ids=[e["id"] for e in b["sources"]],reviewer=b["reviewer"],scope="synthetic")
        if exact["packet"]["brief"]!=p["brief"]:raise ValueError("Development brief differs from approved personal sources")
        if set(d)!={"attest","reviewer","uid","source_id"} or b["is_player"]:
            raise ValueError("Invalid NPC development decision")
        r=s["development"];name=b["actor"]
        sources=[e for e in b["sources"] if e["id"]==d["source_id"]]
        calls=[c for c in proposal["calls"] if c.get("uid")==d["uid"]]
        if len(sources)!=1 or len(calls)!=1 or proposal["brief_hash"]!=p["brief"]["hash"] or proposal["actor"]!=name:
            raise ValueError("Development lacks exact personal source")
        call=calls[0];topic=call.get("arguments",{}).get("name","").casefold()
        expected={"actor":name,"topic":topic,"source_id":d["source_id"],"source_hash":digest(sources[0]),
            "proposal_hash":p["proposal"]["hash"],"uid":d["uid"],"minute":before["minute"],
            "interpretation":call.get("result"),"reviewer":d["reviewer"]}
        if r!=expected or not topic.startswith(("belief: ","relationship: ","commitment: ")):
            raise ValueError("Development changed exact reviewed interpretation")
        if old_ledger["npcs"]!=new_ledger["npcs"]:
            # Keep the entire identity gate. Report only field names, not
            # private NPC identities, profile contents or personal memory.
            fields=set()
            for name in set(old_ledger["npcs"])|set(new_ledger["npcs"]):
                prior=old_ledger["npcs"].get(name);actual=new_ledger["npcs"].get(name)
                if prior is None or actual is None:fields.add("roster_membership")
                else:fields.update(k for k in set(prior)|set(actual) if prior.get(k)!=actual.get(k) or (k in prior)!=(k in actual))
            raise ValueError("Development rewrote native NPC record fields: "+", ".join(sorted(fields)))
        key="edward.psychology."+digest({"actor":name,"topic":topic,"source":d["source_id"]})
    if added[0]["actor"]!=name or json.loads(added[0]["text"])!=r:
        raise ValueError("Preparation journal receipt changed")
    if key in old_ledger["world_facts"] or new_ledger["world_facts"]!=old_ledger["world_facts"]|{key:digest(r)}:
        raise ValueError("Preparation receipt not retained in native facts")
    return s["world"]

def stage(pair,*,kind,brief,proposal,decision):
    if not isinstance(decision,dict) or decision.get("attest") is not True:
        raise ValueError("Explicit independent preparation review required")
    if kind=="creation":
        from integrations.adventure_talemate_creator import stage as create
        s=create(pair,brief,proposal,**decision,scope="synthetic")
    elif kind=="psychology":
        from integrations.adventure_talemate_progression import stage_psychology
        if set(decision)!={"attest","reviewer","uid","source_id"}:raise ValueError("Exact development decision required")
        s=stage_psychology(validate_session(pair)["world"],brief,proposal,
            **{k:v for k,v in decision.items() if k!="attest"},scope="synthetic")
    else:raise ValueError("Unsupported native preparation")
    record=seal({"scope":"synthetic","pair":pair["sha256"],"kind":kind,
        "brief":brief,"proposal":proposal,"decision":decision,"staged":s})
    validate(pair,record)
    return record

def verify_followup(pair,record,world):
    """The next actual native turn must retain the exact preparation prefix."""
    prepared=validate(pair,record)
    _,old=native_journal(prepared);new,log=native_journal(world)
    added=match_journal_extension(old,log)
    if old[-1]["id"]<log[0]["id"]:raise ValueError("Preparation receipt was evicted")
    s=record["packet"]["staged"]["packet"]
    name=s["receipt"]["name"] if record["packet"]["kind"]=="creation" else s["development"]["actor"]
    final=_native_ledger(new)
    if name not in final["npcs"]:
        raise ValueError("Prepared NPC missing from subsequent world")
    before=_native_ledger(prepared["packet"])["world_facts"]
    original=_native_ledger(pair["packet"]["world"]["packet"])["world_facts"]
    keys=set(before)-set(original)
    if len(keys)!=1 or any(final["world_facts"].get(k)!=before[k] for k in keys):
        raise ValueError("Prepared private receipt not retained in next native world")
    return added


def verify_native_memory(pair,record,world):
    """Independently restore next native checkpoint and check actual NPC memory.

    This runs only inside the original Concordia worker. Rehydration, if
    needed, is on a disposable check scene, not a change to the candidate.
    """
    import copy
    from integrations.adventure_checkpoint import restore
    from integrations.adventure_emotions import DEVELOPMENT_TAG,current_developments
    from scripts.native_session_rehearsal import close,factory
    from concordia.components.agent.memory import DEFAULT_MEMORY_COMPONENT_KEY
    from examples.adventure import roster_manager,world_ledger
    verify_followup(pair,record,world)
    p=record["packet"];s=p["staged"]["packet"]
    session=restore(copy.deepcopy(world),factory=lambda:factory([]),scope="synthetic")
    try:
        sim=session[0];name=s["receipt"]["name"] if p["kind"]=="creation" else s["development"]["actor"]
        npc=sim.ledger.get_npc(name)
        if npc is None:raise ValueError("Prepared NPC unavailable after native restore")
        live=sim.roster.get_live_entity(name)
        if live is None:
            live=sim.roster.rehydrate_from_cold(name,target_tier=world_ledger.NpcTier.WARM)
        if p["kind"]=="psychology":
            r=s["development"]
            expected={k:r[k] for k in ("topic","source_id","interpretation")}
            memory=live.get_component(DEFAULT_MEMORY_COMPONENT_KEY)
            if not any(json.loads(x[len(DEVELOPMENT_TAG):])==expected for x in current_developments(memory)):
                raise ValueError("Next native save lost the personal development")
        else:
            profile=p["proposal"]["packet"]["profile"];a=profile["attributes"]
            if npc.goal!=a["goal"] or npc.secret!=a["secret"]:raise ValueError("Next native save lost new NPC identity")
            own=str(roster_manager.extract_entity_memories(live))
            if a["formative_memory"] not in own:raise ValueError("Next native save lost formative memory")
    finally:close(session)
