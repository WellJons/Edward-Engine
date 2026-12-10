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
