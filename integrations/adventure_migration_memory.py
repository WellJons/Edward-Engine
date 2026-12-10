"""Native personal-memory staging for the private migration rehearsal.

This adapter writes only to a disposable synthetic Adventure checkpoint.
It does not generate an event, alter capabilities or activate canon.
A trusted operator must independently approve each exact source entry.
"""
from __future__ import annotations
import copy
from core.turns import digest
from integrations.canon_migration_mapping import (review_actor_claims,review_actor_material,material_candidates)
from integrations.adventure_talemate_checkpoint import native_journal
from integrations.adventure_turn_review import model_profile,_native_ledger

def stage_recollections(base,capture,mapping,claims,material,*,binding,scope,factory=None):
    """Import reviewed old recollections into one actual native NPC memory.

    Require the host's exact binding to the target checkpoint and source
    actor/location, not matching names alone. Character traits and relation
    assessments remain separate material; only source memories enter here.
    """
    from scripts.native_session_rehearsal import snapshot,close,factory as fixture_factory
    from integrations.adventure_checkpoint import restore
    from integrations.adventure_physical import deceased
    from examples.adventure.roster_manager import add_memory_direct,extract_entity_memories
    if scope!="synthetic":
        raise ValueError("Synthetic private memory rehearsal only")
    p,log=native_journal(base)
    if model_profile(p)!={"mode":"fixture"}:
        raise ValueError("No real model or canonical import qualified")
    c=claims["packet"]
    m=material["packet"]
    actor=c["actor"]
    if m["actor"]!=actor or m["native_name"]!=c["native_name"]:
        raise ValueError("Personal source actor mismatch")
    if claims!=review_actor_claims(capture,mapping,actor=actor,
            reviewed_hashes=[r["candidate"] for r in c["recollections"]],reviewer=c["reviewer"]):
        raise ValueError("Changed claim recollection review")
    offered=material_candidates(capture,mapping,actor=actor)
    selected=m["memory"]+m["characterization"]+m["relationships"]
    # Reconstruct the original selection order from the original categories.
    # The reviewed output groups by category, so rebuilding from grouped
    # order yields exactly the same per-category sequence and envelope.
    if material!=review_actor_material(capture,mapping,offered,
            reviewed_hashes=[r["candidate"] for r in selected],reviewer=m["reviewer"]):
        raise ValueError("Changed personal material review")
    name=c["native_name"]
    entry=next(a for a in mapping["packet"]["actors"] if a["actor"]==actor)
    if (not isinstance(binding,dict) or set(binding)!={"base","capture","mapping","actor","native_name",
            "source_location","native_location","reviewer"}
        or binding["base"]!=base["sha256"] or binding["capture"]!=capture["hash"]
        or binding["mapping"]!=mapping["hash"] or binding["actor"]!=actor
        or binding["native_name"]!=name or binding["source_location"]!=entry["source_location"]
        or not isinstance(binding["reviewer"],str) or not binding["reviewer"].strip()
        or len(binding["reviewer"])>500 or entry["controller"]!="world"):
        raise ValueError("Exact reviewed source-to-native NPC binding required")
    texts=[]
    for r in c["recollections"]:
        texts.append("Imported prior recollection (not a new event): "+r["text"])
    for r in m["memory"]:
        texts.append("Imported personal recollection (not a new event): "+r["text"])
    for r in m["relationships"]:
        if r["key"]=="source_memory":
            texts.append("Imported relationship recollection (not a new event): "+r["text"])
    if not texts or len(texts)!=len(set(texts)):
        raise ValueError("Expected distinct reviewed personal recollections")
    session=restore(copy.deepcopy(base),factory=factory or (lambda:fixture_factory([])),scope=scope)
    try:
        sim=session[0]
        w=sim.ledger
        with w.lock:
            npc=w.get_npc(name)
            live=sim.roster.get_live_entity(name)
            if (name==w.player_name or npc is None or live is None or deceased(w,name)
                or npc.location_id!=binding["native_location"]):
                raise ValueError("Reviewed living native actor at the expected location required")
            old=extract_entity_memories(live)
            if any(t in old for t in texts):
                raise ValueError("Reviewed recollection already present")
            for text in texts:
                add_memory_direct(live,text)
            actual=extract_entity_memories(live)
            if any(t not in actual for t in texts):
                raise ValueError("Native personal memory import incomplete")
        world=snapshot(session)
        new,new_log=native_journal(world)
        if (new_log!=log or new["minute"]!=p["minute"]
            or _native_ledger(new)!=_native_ledger(p)
            or any(new[k]!=p[k] for k in ("physical","resources","routes","notices","journeys","couriers"))):
            raise ValueError("Memory import changed unrelated world state")
        from integrations.adventure_macro import compare_saved_macro
        if compare_saved_macro(p["macro"],new["macro"]):
            raise ValueError("Memory import changed macro state")
        receipt={"scope":scope,"base":base["sha256"],"world":world,
            "binding_hash":digest(binding),"claims":claims["hash"],"material":material["hash"],
            "memory_hashes":[digest(t) for t in texts],"actor":name,
            "status":"private_native_memory_candidate","publication_allowed":False}
        return {"packet":receipt,"hash":digest(receipt)}
    finally:
        close(session)
