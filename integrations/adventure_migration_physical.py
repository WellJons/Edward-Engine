"""Stage reviewed physical profiles through original checkpoint restoration.

Only a disposable synthetic fork. No fabricated wounds, historical attacks,
resource deposits, advancement receipts or real-model calls.
"""
from __future__ import annotations
import copy
from core.turns import digest
from integrations.canon_migration_physical import review_profile
from integrations.adventure_checkpoint import _digest,restore
from integrations.adventure_talemate_checkpoint import native_journal
from integrations.adventure_turn_review import _native_ledger,model_profile

def stage_profile(base,capture,identities,mapping,review,*,binding,scope,factory=None):
    from scripts.native_session_rehearsal import snapshot,close,factory as fixture_factory
    from integrations.adventure_macro import compare_saved_macro
    from integrations.adventure_physical import deceased
    if scope!="synthetic":
        raise ValueError("Synthetic physical migration only")
    p,log=native_journal(base)
    if model_profile(p)!={"mode":"fixture"} or p["physical"] is None:
        raise ValueError("Existing synthetic physical checkpoint required")
    r=review["packet"]
    if review!=review_profile(capture,identities,mapping,actor=r["actor"],
            holder=r["profile"]["holder"],reviews=r["reviews"],reviewer=r["reviewer"]):
        raise ValueError("Changed physical profile review")
    name=r["native_name"]
    source=next(a for a in identities["packet"]["actors"] if a["actor"]==r["actor"])
    if (not isinstance(binding,dict) or set(binding)!={"base","capture","mapping","actor","native_name",
            "source_location","native_location","reviewer"}
        or binding["base"]!=base["sha256"] or binding["capture"]!=capture["hash"]
        or binding["mapping"]!=mapping["hash"] or binding["actor"]!=r["actor"]
        or binding["native_name"]!=name or binding["source_location"]!=source["source_location"]
        or not isinstance(binding["reviewer"],str) or not binding["reviewer"].strip()
        or len(binding["reviewer"])>500):
        raise ValueError("Exact reviewed source-to-native physical binding required")
    ledger=_native_ledger(p)
    if source["controller"]=="player":
        if name!=p["player"]:
            raise ValueError("Human identity differs")
        location=ledger["player_location_id"]
    else:
        if name==p["player"] or name not in ledger["npcs"]:
            raise ValueError("NPC identity differs")
        location=ledger["npcs"][name]["location_id"]
    if location!=binding["native_location"] or location.startswith("edward_transit_"):
        raise ValueError("Physical actor location differs")
    changed=copy.deepcopy(p)
    phys=changed["physical"]
    old=phys["profiles"].get(name)
    new=copy.deepcopy(r["profile"])
    if not new["abilities"]:
        raise ValueError("No reviewed capabilities selected")
    if old is not None:
        if old["holder"]!=new["holder"] or set(old["abilities"])&set(new["abilities"]):
            raise ValueError("Existing physical capability or holder cannot be overwritten")
        new=copy.deepcopy(old)
        new["abilities"].update(r["profile"]["abilities"])
    phys["profiles"][name]=new
    staged={"packet":changed,"sha256":_digest(changed)}
    session=restore(staged,factory=factory or (lambda:fixture_factory([])),scope=scope)
    try:
        if deceased(session[0].ledger,name):
            raise ValueError("Cannot activate profile for deceased actor")
        world=snapshot(session)
        saved,new_log=native_journal(world)
        if (saved["physical"]!=phys or new_log!=log or saved["minute"]!=p["minute"]
            or _native_ledger(saved)!=ledger
            or any(saved[k]!=p[k] for k in ("resources","routes","notices","journeys","couriers"))
            or compare_saved_macro(saved["macro"],p["macro"])):
            raise ValueError("Physical import changed unrelated native state")
        receipt={"scope":scope,"base":base["sha256"],"world":world,"profile_review":review["hash"],
            "binding_hash":digest(binding),"actor":name,"status":"private_native_profile_candidate",
            "publication_allowed":False}
        return {"packet":receipt,"hash":digest(receipt)}
    finally:
        close(session)


def stage_condition(base,capture,identities,mapping,review,*,binding,scope,factory=None):
    """Import a reviewed present restriction, not a fictional earlier hit."""
    from integrations.canon_migration_physical import review_condition
    from scripts.native_session_rehearsal import snapshot,close,factory as fixture_factory
    from integrations.adventure_macro import compare_saved_macro
    if scope!="synthetic":
        raise ValueError("Synthetic prior condition import only")
    p,log=native_journal(base)
    if model_profile(p)!={"mode":"fixture"} or p["physical"] is None:
        raise ValueError("Existing synthetic physical checkpoint required")
    r=review["packet"]
    fields=("actor","field","source_hash","blocks","prevents_movement","min_recovery_minutes","evidence","reviewer")
    if review!=review_condition(capture,identities,mapping,**{k:r[k] for k in fields}):
        raise ValueError("Changed prior condition review")
    name=r["native_name"]
    source=next(a for a in identities["packet"]["actors"] if a["actor"]==r["actor"])
    if (not isinstance(binding,dict) or set(binding)!={"base","capture","mapping","actor","native_name",
            "source_location","native_location","reviewer"}
        or binding["base"]!=base["sha256"] or binding["capture"]!=capture["hash"]
        or binding["mapping"]!=mapping["hash"] or binding["actor"]!=r["actor"]
        or binding["native_name"]!=name or binding["source_location"]!=source["source_location"]
        or not isinstance(binding["reviewer"],str) or not binding["reviewer"].strip() or len(binding["reviewer"])>500):
        raise ValueError("Exact reviewed source-to-native condition binding required")
    ledger=_native_ledger(p)
    if source["controller"]=="player":
        if name!=p["player"]:
            raise ValueError("Human identity differs")
        location=ledger["player_location_id"]
    else:
        if name==p["player"] or name not in ledger["npcs"]:
            raise ValueError("NPC identity differs")
        location=ledger["npcs"][name]["location_id"]
    if location!=binding["native_location"] or location.startswith("edward_transit_"):
        raise ValueError("Physical actor location differs")
    session=restore(copy.deepcopy(base),factory=factory or (lambda:fixture_factory([])),scope=scope)
    try:
        phys=session[2].physical
        ident="integration-test-prior-"+digest([capture["hash"],r["actor"],r["field"]])[:40]
        if any(i["id"]==ident for i in p["physical"]["injuries"]):
            raise ValueError("Prior condition already imported")
        injury=phys.record_condition(id=ident,actor=name,kind="prior_condition",
            origin="legacy:"+r["source_hash"],description=r["description"],blocks=r["blocks"],
            prevents_movement=r["prevents_movement"],evidence=r["evidence"],
            min_recovery_minutes=r["min_recovery_minutes"])
        world=snapshot(session)
        saved,new_log=native_journal(world)
        newphys=saved["physical"]
        if (new_log!=log or saved["minute"]!=p["minute"] or _native_ledger(saved)!=ledger
            or any(saved[k]!=p[k] for k in ("resources","routes","notices","journeys","couriers"))
            or compare_saved_macro(saved["macro"],p["macro"])
            or any(newphys[k]!=v for k,v in p["physical"].items() if k!="injuries")
            or [i for i in newphys["injuries"] if i["id"]!=ident]!=p["physical"]["injuries"]
            or not any(i["id"]==ident and i["attempt"] is None and i["kind"]=="prior_condition"
                for i in newphys["injuries"])):
            raise ValueError("Prior condition import changed unrelated native state")
        receipt={"scope":scope,"base":base["sha256"],"world":world,"condition_review":review["hash"],
            "binding_hash":digest(binding),"condition_id":injury.id,"actor":name,
            "status":"private_native_condition_candidate","publication_allowed":False}
        return {"packet":receipt,"hash":digest(receipt)}
    finally:
        close(session)
