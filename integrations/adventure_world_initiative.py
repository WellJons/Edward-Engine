"""Fair native HOT/WARM NPC turns without another NPC scheduler or clock.

This adapter only picks among ACTUAL instantiated Concordia Adventure actors.
Their StoryDirector, RosterManager, resolver and world clock own decisions,
outcomes, memory and life cycle. No auto-activation of COLD people, unearned
knowledge, model-created authority or actions for the human player.
"""
from __future__ import annotations

from integrations.adventure_emotions import SALIENT_TAG


def rank_candidates(rows, *, limit=3):
    """Pure ordering by native last_active_tick, not by authored plot importance.

    Explicitly addressed/salient local people must get the first chance to
    react, but otherwise the least recently active across BOTH native tiers
    acts first. Stable tie-break is local before remote, then name. A recent
    local action advances the original native tick and naturally lets older
    remote actors through; no parallel cooldown or virtual-time counter.
    """
    if (type(limit) is not int or not 1<=limit<=8
        or not isinstance(rows,(list,tuple)) or len(rows)>512):
        raise ValueError("Bounded native world initiative candidates required")
    accepted=[]
    seen=set()
    for r in rows:
        if (not isinstance(r,dict)
            or set(r)!={"actor","tier","last_active_tick","local_salient"}
            or not isinstance(r["actor"],str) or not r["actor"].strip()
            or len(r["actor"])>160 or r["actor"] in seen
            or r["tier"] not in ("hot","warm")
            or type(r["last_active_tick"]) is not int or r["last_active_tick"]<0
            or type(r["local_salient"]) is not bool
            or (r["tier"]=="warm" and r["local_salient"])):
            raise ValueError("Only eligible, distinct original native actor states")
        seen.add(r["actor"])
        accepted.append(r)
    accepted.sort(key=lambda x: (
        not x["local_salient"], x["last_active_tick"],
        x["tier"]!="hot", x["actor"]))
    ordered=[]
    # The least-recently-active personally salient local actor gets the first chance to react.
    # If other WARM citizens are active, reserve the next slot for the
    # least-recently-active remote actor. A crowded local scene must not
    # monopolize every autonomous continuation indefinitely.
    salient=next((r for r in accepted if r["local_salient"]),None)
    if salient is not None:
        ordered.append(salient)
    remote=next((r for r in accepted if r["tier"]=="warm"),None)
    if salient is not None and remote is not None and len(ordered)<limit and remote is not salient:
        ordered.append(remote)
    selected={r["actor"] for r in ordered}
    ordered.extend(r for r in accepted if r["actor"] not in selected)
    return [{"kind":"local_initiative" if r["tier"]=="hot" else "remote_initiative",
             "actor":r["actor"]} for r in ordered[:limit]]


def opportunities(sim, *, scope, limit=3):
    """Inspect one stopped native Adventure state; never choose the action."""
    from examples.adventure.adventure_prefab import AdventureSimulation
    from examples.adventure.world_ledger import NpcTier
    from integrations.adventure_physical import deceased
    if (scope!="synthetic" or not isinstance(sim,AdventureSimulation)
        or sim.is_turn_busy() or type(limit) is not int or not 1<=limit<=8):
        raise ValueError("Native initiative requires a stopped synthetic Adventure world")
    w=sim.ledger
    with w.lock:
        if deceased(w,w.player_name):
            return []
        rows=[]
        observations=sim.observation_queue.get_all()
        # Native roster tiers are already bounded by attention/memory limits.
        # Thousands of COLD background residents must not block their active
        # neighbors from deciding things independently.
        npc_list=(w.npcs_in_tier(NpcTier.HOT)+w.npcs_in_tier(NpcTier.WARM))
        if len(npc_list)>512:
            raise ValueError("Too many simultaneously active native NPCs")
        for npc in npc_list:
            if (npc.name==w.player_name or npc.tier.value not in ("hot","warm")
                or npc.location_id.startswith("edward_transit_")
                or w.get_location(npc.location_id) is None
                or deceased(w,npc.name) or sim.roster.get_live_entity(npc.name) is None):
                continue
            local=npc.location_id==w.player_location_id
            if (npc.tier.value=="hot")!=local:
                continue
            salient=local and (npc.directly_addressed or any(
                isinstance(t,str) and t.startswith(SALIENT_TAG+" ")
                for t in observations.get(npc.name,())))
            rows.append({"actor":npc.name,"tier":npc.tier.value,
                         "last_active_tick":npc.last_active_tick,
                         "local_salient":bool(salient)})
        return rank_candidates(rows,limit=limit)
