"""Historical controller authority across reviewed terminal handoffs.

A minute alone cannot distinguish actions before and after a handoff at
the same world minute. Freeze the exact existing receipt IDs and hashes.
No renaming historical actors, rewriting controllers or resetting time.
Private synthetic checkpoint validation; not a new simulation.
"""
from __future__ import annotations
import copy
import re
from core.turns import digest

KEY="edward.successor.control_history"
KINDS=("attempts","reactions")

def _hash(v):
    return isinstance(v,str) and bool(re.fullmatch(r"[a-f0-9]{64}",v))

def validate_history(physical,player,anchor):
    """Return historical receipt roles; unlisted receipts belong to current epoch.

    The caller must additionally validate the native physical receipts and
    retired NPC identities using the original PhysicalBinding. The anchor
    is stored in protected native world facts; hashes bind data, not signatures.
    """
    epochs=physical.get("controller_epochs",[])
    if not isinstance(epochs,list) or len(epochs)>32:
        raise ValueError("Invalid controller history")
    if not epochs:
        if anchor is not None:
            raise ValueError("Missing anchored controller history")
        return {},None
    if anchor!=digest(epochs):
        raise ValueError("Controller history differs from native anchor")
    indexed={}
    for kind in KINDS:
        records=physical[kind]
        indexed[kind]={r["id"]:r for r in records}
        if len(indexed[kind])!=len(records):
            raise ValueError("Duplicate historical controller receipt")
    deaths={d["actor"]:d for d in physical.get("deaths",[])}
    roles={}
    former=set()
    previous=None
    last_minute=None
    for e in epochs:
        if (not isinstance(e,dict) or set(e)!={"previous","successor","minute","base","handoff","death","receipts"}
            or not all(isinstance(e[k],str) and e[k].strip() for k in ("previous","successor"))
            or e["previous"]==e["successor"] or e["previous"] in former or e["successor"] in former
            or (previous is not None and e["previous"]!=previous)
            or type(e["minute"]) is not int or not 0<=e["minute"]<=physical["minute"]
            or (last_minute is not None and e["minute"]<last_minute)
            or not all(_hash(e[k]) for k in ("base","handoff","death"))
            or e["previous"] not in deaths or digest(deaths[e["previous"]])!=e["death"]
            or deaths[e["previous"]]["minute"]>e["minute"]
            or not isinstance(e["receipts"],dict) or set(e["receipts"])!=set(KINDS)):
            raise ValueError("Invalid terminal controller epoch")
        for kind in KINDS:
            entries=e["receipts"][kind]
            if not isinstance(entries,dict):
                raise ValueError("Invalid frozen controller receipts")
            for ident,h in entries.items():
                key=(kind,ident)
                r=indexed[kind].get(ident)
                role="player" if r and r["actor"]==e["previous"] else "world"
                if (r is None or key in roles or not _hash(h) or digest(r)!=h
                    or r["actor"] in former or r.get("target") in former
                    or r["controller"]!=role or r["minute"]>e["minute"]
                    or (last_minute is not None and r["minute"]<last_minute)):
                    raise ValueError("Changed historical controller receipt")
                roles[key]=role
        former.add(e["previous"])
        previous=e["successor"]
        last_minute=e["minute"]
    if previous!=player:
        raise ValueError("Controller history does not end at current protagonist")
    for kind,records in indexed.items():
        for ident,r in records.items():
            if (kind,ident) not in roles and (r["minute"]<last_minute
                or r["actor"] in former or r.get("target") in former
                or r["controller"]!=("player" if r["actor"]==player else "world")):
                raise ValueError("Unbound or invalid current controller receipt")
    return roles,last_minute

def stage_history(world,*,selection,handoff,scope):
    """Prepare exact physical history for a future native identity switch.

    Does not mutate the source world, its physical packet or the scheduler.
    The returned anchor and packet are inseparable migration inputs.
    """
    from integrations.adventure_successor import prepare_handoff
    from integrations.adventure_turn_review import _native_ledger
    if scope!="synthetic" or handoff!=prepare_handoff(world,selection=selection,scope=scope):
        raise ValueError("Exact reviewed synthetic handoff required")
    p=world["packet"]
    physical=copy.deepcopy(p["physical"])
    old=p["player"]
    actor=handoff["packet"]["actor"]
    facts=_native_ledger(p)["world_facts"]
    roles,_=validate_history(physical,old,facts.get(KEY))
    # No unresolved encounter may straddle a controller switch.
    outcomes={r["incoming"] for r in physical.get("outcomes",[])}
    responses={r["id"] for r in physical["reactions"]}
    if (any(r["incoming"] not in outcomes for r in physical["reactions"])
        or any(a["target"] is not None and a["id"] not in responses and a["id"] not in outcomes
               for a in physical["attempts"])):
        raise ValueError("Resolve physical exchanges before handoff")
    death=next(d for d in physical["deaths"] if d["actor"]==old)
    epochs=physical.get("controller_epochs",[])
    entries={kind:{r["id"]:digest(r) for r in physical[kind]
        if (kind,r["id"]) not in roles} for kind in KINDS}
    epoch={"previous":old,"successor":actor,"minute":p["minute"],
        "base":world["sha256"],"handoff":handoff["hash"],"death":digest(death),
        "receipts":entries}
    physical["controller_epochs"]=epochs+[epoch]
    anchor=digest(physical["controller_epochs"])
    validate_history(physical,actor,anchor)
    packet={"scope":scope,"base":world["sha256"],"handoff":handoff["hash"],
        "actor":actor,"physical":physical,"anchor":anchor,
        "status":"controller_history_prepared","controller_migrated":False,"publication_allowed":False}
    return {"packet":packet,"hash":digest(packet)}
