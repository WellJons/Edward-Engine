"""Offer personal Talemate progression from original resolved WARM outcomes.

A remote intention is not a fact. A fired native warm storylet is a personal
experience of its actor. A resolved directly addressed utterance is an
experience of its speaker and named listener, not proof of its claims.
The original Talemate progression adapter proposes subjective changes afterward.
No parallel psyche model, automatic conversion to beliefs or global gossip.
"""
from __future__ import annotations

import json
from core.turns import digest
from integrations.adventure_talemate_scene import _entry


def dialogue_participants(entry):
    """Exact participants of an actual native directed speech receipt."""
    if entry.get("kind")!="offscreen_address":return ()
    actor=entry.get("actor")
    try:
        data=json.loads(entry["text"])
        address=data["address"]
        recipient=address["recipient"];words=address["words"]
    except (ValueError,TypeError,KeyError):
        return ()
    if (not isinstance(data,dict) or set(data)!={"address"}
        or not isinstance(address,dict) or set(address)!={"recipient","words"}
        or not isinstance(actor,str) or not actor.strip()
        or not isinstance(recipient,str) or not recipient.strip() or actor==recipient
        or not isinstance(words,str) or not 1<=len(words.strip())<=500
        or "\n" in words or "\r" in words):
        return ()
    return (actor,recipient)


def pending_sources(log, facts, actors, fired, *, limit=3):
    """Pure bounded selection from original world receipts, newest first."""
    if (type(limit) is not int or not 1<=limit<=8
        or not isinstance(log,list) or not isinstance(facts,dict)
        or not isinstance(actors,(set,frozenset))
        or not isinstance(fired,dict)):
        raise ValueError("Invalid native offscreen progression inputs")
    processed=set()
    for e in log:
        if e.get("kind")=="psychology_review":
            try:
                r=json.loads(e["text"])
            except (TypeError, ValueError, KeyError) as error:
                raise ValueError("Invalid reviewed individual psychology record") from error
            if (not isinstance(r,dict) or not isinstance(r.get("actor"),str)
                or type(r.get("source_id")) is not int):
                raise ValueError("Invalid reviewed individual psychology receipt")
            processed.add((r["actor"],r["source_id"]))
    options=[]
    # One latest conversation per participant/counterpart pair within this
    # inspection. Older sources remain available for explicit private review.
    dialogue_pairs=set()
    for e in reversed(log):
        if e.get("kind")=="offscreen_address":
            parties=dialogue_participants(e)
            if not parties:continue
            source=_entry(e)
            for actor,peer in (parties,parties[::-1]):
                pair=(actor,peer)
                if actor not in actors or pair in dialogue_pairs:continue
                dialogue_pairs.add(pair)
                ident=source["id"]
                key="edward.psychology.disposition."+digest({"actor":actor,"source":ident})
                if key not in facts and (actor,ident) not in processed:
                    options.append({"actor":actor,"source_id":ident,"source_hash":digest(source)})
                    if len(options)>=limit:return options
            continue
        if e.get("kind")!="offscreen_resolution" or e.get("actor") not in actors:
            continue
        source=_entry(e)
        try:
            r=json.loads(source["text"])
        except (ValueError,TypeError) as error:
            raise ValueError("Malformed native offscreen resolution receipt") from error
        if (not isinstance(r,dict) or not isinstance(r.get("beat"),str)
            or not r["beat"].strip()
            or type(r.get("minute")) is not int or r["minute"]<0
            or not any(k in r and bool(r[k]) for k in (
                "changes","transfer","shipment","political"))
            or fired.get(r["beat"],0)<1):
            raise ValueError("Personal source requires an actual resolved native storylet")
        actor=source["actor"]
        ident=source["id"]
        key="edward.psychology.disposition."+digest({"actor":actor,"source":ident})
        if key in facts or (actor,ident) in processed:
            continue
        options.append({"actor":actor,"source_id":ident,
                        "source_hash":digest(source)})
        if len(options)>=limit:
            break
    return options


def opportunities(sim, *, scope, limit=3):
    """Inspect actual original native roster and fire log, not planned beats."""
    from examples.adventure.adventure_prefab import AdventureSimulation
    from examples.adventure.world_ledger import NpcTier
    from integrations.adventure_physical import deceased
    if (scope!="synthetic" or not isinstance(sim,AdventureSimulation)
        or sim.is_turn_busy() or type(limit) is not int or not 1<=limit<=8):
        raise ValueError("Stopped synthetic native world required for offscreen development")
    w=sim.ledger
    with w.lock:
        active=w.npcs_in_tier(NpcTier.HOT)+w.npcs_in_tier(NpcTier.WARM)
        actors={r.name for r in active
            if r.name!=w.player_name
            and not deceased(w,r.name)
            and sim.roster.get_live_entity(r.name) is not None}
        return pending_sources(w.get_narrative_log(),w.to_dict()["world_facts"],
                               actors,w.story.fired,limit=limit)
