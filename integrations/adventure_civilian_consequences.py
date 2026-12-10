"""Reviewed fictional civilian consequences using original Deep Time APIs.

No extra population simulator, automatic casualty estimation, invented
geography or conversion of local military stocks into macro population.
Only explicit fixture mapping and already resolved civilian consequences.
"""
from __future__ import annotations
import copy
import json
import math
from core.turns import digest
from integrations.adventure_military import _ID,_seal
from integrations.adventure_checkpoint import restore
from integrations.adventure_talemate_checkpoint import native_journal
from integrations.adventure_talemate_scene import _entry

def stage_civilian_effect(base,*,source_id,source_hash,polity,harvest_loss,cycles,
                          civilian_death_fraction,grain_loss,reviewer,scope,factory=None):
    """Apply one independently reviewed macro consequence on a private fork.

    Native Civilization.strike sets an agricultural disruption and reduces
    population. Native ledger records reviewed grain loss. Later native
    macro steps, not this adapter, determine food shortage and recovery.
    Fractions are diagnostic authored quantities, not casualty estimates.
    """
    from integrations.adventure_turn_review import model_profile
    from scripts.native_session_rehearsal import snapshot,close,factory as fixture_factory
    def fraction(v):
        return type(v) in (float,int) and math.isfinite(v) and 0<=v<=1
    if (scope!="synthetic" or type(source_id) is not int or source_id<1
        or not isinstance(polity,str) or not _ID.fullmatch(polity)
        or not fraction(harvest_loss) or not fraction(civilian_death_fraction)
        or type(cycles) is not int or not 0<=cycles<=12
        or bool(harvest_loss)!=bool(cycles)
        or type(grain_loss) not in (int,float) or not math.isfinite(grain_loss) or grain_loss<0
        or not (harvest_loss or civilian_death_fraction or grain_loss)
        or not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>500):
        raise ValueError("Explicit reviewed fictional civilian consequences required")
    p,log=native_journal(base)
    if model_profile(p)!={"mode":"fixture"}:
        raise ValueError("Only fixture world forks are qualified")
    sources=[_entry(e) for e in log if e["id"]==source_id]
    if (len(sources)!=1 or digest(sources[0])!=source_hash
        or sources[0]["kind"] not in ("scene_resolution","npc_resolution","offscreen_resolution")):
        raise ValueError("Exact retained resolved consequence required")
    source=sources[0]
    loc=source["location_id"]
    suffix=digest({"source":source_id,"polity":polity})
    key="edward.civilian.review."+suffix
    session=restore(copy.deepcopy(base),factory=factory or (lambda:fixture_factory([])),scope=scope)
    try:
        sim,res,_,_,macro=session
        w=sim.ledger
        with w.lock:
            facts=w.to_dict()["world_facts"]
            macro._require_active()
            civ=macro._context.planet.civ
            if (source["tick"]!=w.tick or source["clock"]!=w.format_clock()
                or not w.get_location(loc) or loc.startswith("edward_transit_")
                or facts.get("edward.civilian.polity."+loc)!=polity or polity not in civ.polities
                or macro.cycle!=macro.due_cycle() or key in facts):
                raise ValueError("Established local-to-polity mapping and unused current consequence required")
            person=civ.polities[polity]
            before={"population":person.population,"blight":list(person.blight),"grain":civ.stock(polity,"grain")}
            if grain_loss>before["grain"] or (cycles and person.blight[1]>0):
                raise ValueError("Insufficient grain or existing agricultural disruption requires separate review")
            if grain_loss:
                actual=civ.ledger.withdraw(polity,"grain",grain_loss,"reviewed-civilian:"+suffix)
                if actual!=grain_loss:
                    raise RuntimeError("Unexpected native grain withdrawal; discard fork")
            civ.strike(polity,harvest_loss,cycles,civilian_death_fraction)
            after={"population":person.population,"blight":list(person.blight),"grain":civ.stock(polity,"grain")}
            if (not math.isclose(after["population"],before["population"]*(1-civilian_death_fraction))
                or not math.isclose(after["grain"],before["grain"]-grain_loss)
                or after["blight"]!=( [harvest_loss,cycles] if cycles else before["blight"])
                or not civ.ledger.is_conserved()):
                raise RuntimeError("Unexpected native civilian outcome; discard fork")
            receipt={"source_id":source_id,"source_hash":source_hash,"polity":polity,"location":loc,
                "cycle":macro.cycle,"minute":w.clock_minutes,"before":before,"after":after,
                "reviewer":reviewer}
            w.set_world_fact(key,digest(receipt))
            w.append_narrative_entry(kind="civilian_review",actor=polity,
                text=json.dumps(receipt,sort_keys=True,ensure_ascii=False),location_id=loc)
        return _seal({"scope":scope,"base":base["sha256"],"world":snapshot(session),
            "receipt":receipt,"status":"candidate_needs_director_review","publication_allowed":False})
    finally:
        close(session)
