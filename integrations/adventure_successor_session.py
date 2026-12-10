"""Restricted same-world native controller migration for diagnostic fixtures.

The original Adventure factory constructs identity-bound GM and human
components. Restore the reviewed old world into that construction, not a
renamed old human controller. This first qualification deliberately accepts
only a co-located active successor with no player-specific story system in
use. Broader migrations require explicit policies for those data.
"""
from __future__ import annotations
import copy
from core.turns import digest
from integrations.adventure_checkpoint import _digest,restore,validate
from integrations.adventure_successor import stage_ledger_projection
from integrations.adventure_turn_review import _native_ledger

def migrate(world,projection,*,selection,handoff,inventory,status,reviewer,scope,factory=None):
    """Return a stopped synthetic native session under the selected new human.

    No source session mutation, human input, time advance or publication.
    The input projection is rederived exactly. Only trusted private host
    code may call this seam. New inventory/status require independent review.
    """
    from scripts.native_session_rehearsal import factory as fixture_factory,snapshot,close
    from concordia.components.agent.memory import DEFAULT_MEMORY_COMPONENT_KEY
    from concordia.components.game_master import make_observation,terminate,interrupt_scheduling,switch_act
    from concordia.contrib.components.game_master.topic_observations import DEFAULT_TOPIC_OBSERVATIONS_COMPONENT_KEY
    from examples.adventure.world_ledger import DEFAULT_WORLD_LEDGER_COMPONENT_KEY
    from examples.adventure.roster_manager import DEFAULT_ROSTER_COMPONENT_KEY
    if scope!="synthetic" or projection!=stage_ledger_projection(world,selection=selection,handoff=handoff,
        inventory=inventory,status=status,reviewer=reviewer,scope=scope):
        raise ValueError("Exact reviewed synthetic ledger projection required")
    old=validate(world)
    p=projection["packet"]
    actor=p["actor"]
    previous=old["player"]
    original=_native_ledger(old)
    story=original["story"]
    if (handoff["packet"]["identity"]["tier"]!="hot"
        or p["ledger"]["player_location_id"]!=original["player_location_id"]
        or story.get("ended") or story.get("sub_minds") or story.get("player_voices")
        or story.get("voice_affinity") or story.get("active_voice_options")
        or story.get("voice_option_log") or story.get("voice_choice_log")
        or story.get("character_initialized") or story.get("journal")
        or story.get("truths") or story.get("clues")
        or any(x!=original["player_location_id"] for x in story.get("visited_location_ids",[]))
        or any(x.get("standing_with_player",0) for x in story.get("factions",{}).values())
        or old.get("couriers") is not None
        or (old.get("journeys") or {}).get("policy") is not None
        or any(t["actor"] in (previous,actor) for t in (old.get("journeys") or {}).get("trips",[]))):
        raise ValueError("Successor requires separately reviewed story, location or custody migration")
    # Original GM controller-bound transient state cannot be transferred
    # blindly. Keep world and other actors; require a quiescent scheduler.
    old_native=old["native_adventure"]
    if set(old_native["entities"])!={previous} or len(old_native["game_masters"])!=1:
        raise ValueError("Expected one native human and GM")
    gm_name=next(iter(old_native["game_masters"]))
    old_gm=old_native["game_masters"][gm_name]["components"]["context_components"]
    scheduler=old_gm[interrupt_scheduling.DEFAULT_SCHEDULER_COMPONENT_KEY]
    if (scheduler.get("event_queue") or scheduler.get("current_event") or scheduler.get("current_polled_entities")
        or any(scheduler.get("pending",{}).get(n) or scheduler.get("timers",{}).get(n)
            for n in (previous,actor))):
        raise ValueError("Resolve pending native scheduler work before migration")
    if factory is None:
        factory=lambda:fixture_factory([],player_name=actor)
    sim=factory()
    session=None
    restore_started=False
    try:
        if sim.ledger.player_name!=actor or sim.player_entity.name!=actor or sim.ledger.get_npc(actor):
            raise ValueError("Factory must build the new human without duplicate NPC")
        template=sim.make_checkpoint_data()
        if set(template["entities"])!={actor} or set(template["game_masters"])!={gm_name}:
            raise ValueError("Incompatible native successor factory")
        fresh_gm=template["game_masters"][gm_name]["components"]["context_components"]
        if set(fresh_gm)!=set(old_gm):
            raise ValueError("Native GM component layout differs")
        gm=copy.deepcopy(old_gm)
        gm[DEFAULT_WORLD_LEDGER_COMPONENT_KEY]=copy.deepcopy(p["ledger"])
        roster=gm[DEFAULT_ROSTER_COMPONENT_KEY]
        if actor not in roster["live_entity_states"]:
            raise ValueError("Selected live actor missing from original roster")
        roster["live_entity_states"].pop(actor)
        roster["archived_memories"].pop(actor,None)
        for k in ("masks","timers","pending"):
            for name in (previous,actor):
                gm[interrupt_scheduling.DEFAULT_SCHEDULER_COMPONENT_KEY][k].pop(name,None)
        gm[terminate.DEFAULT_TERMINATE_COMPONENT_KEY]["stop_requested"]=False
        gm[switch_act.DEFAULT_RESOLUTION_COMPONENT_KEY]["latest_resolved_event"]=""
        queue=gm[make_observation.DEFAULT_MAKE_OBSERVATION_COMPONENT_KEY]["queue"]
        queue.pop(previous,None)
        obs=gm[DEFAULT_TOPIC_OBSERVATIONS_COMPONENT_KEY]
        obs["access"].pop(previous,None)
        obs["access"][actor]=copy.deepcopy(fresh_gm[DEFAULT_TOPIC_OBSERVATIONS_COMPONENT_KEY]["access"].get(actor,[]))
        # Never copy the old human component state. Only the selected NPC's
        # exact memory bank, not old narrator history or private GM data.
        player=template["entities"][actor]["components"]["context_components"]
        player[DEFAULT_MEMORY_COMPONENT_KEY]=copy.deepcopy(handoff["packet"]["memory"])
        template["game_masters"][gm_name]["components"]["context_components"]=gm
        template["raw_log"]=copy.deepcopy(old_native["raw_log"])
        template["checkpoint_counter"]=old_native["checkpoint_counter"]
        packet=copy.deepcopy(old)
        packet.update(player=actor,native_adventure=template,physical=copy.deepcopy(p["physical"]))
        staged={"packet":packet,"sha256":_digest(packet)}
        restore_started=True
        session=restore(staged,factory=lambda:sim,scope=scope)
        sim.roster._sync_player_access()
        sim.topic_obs.set_access(previous,())
        sim.all_engine_entities()
        if (sim.roster.get_live_entity(actor) is not None or sim.ledger.get_npc(actor) is not None
            or sum(e.name==actor for e in sim.entities)!=1 or any(e.name==previous for e in sim.entities)):
            raise ValueError("Native successor identity appears in wrong controller roster")
        if digest(sim.player_entity.get_component(DEFAULT_MEMORY_COMPONENT_KEY).get_state())!=digest(handoff["packet"]["memory"]):
            raise ValueError("Native successor memory differs after restore")
        saved=snapshot(session)
        new=_native_ledger(saved["packet"])
        for k in ("clock_minutes","tick","locations","world_facts","story","narrative_log","player_inventory","player_status","player_location_id"):
            if new[k]!=p["ledger"][k]:
                raise ValueError("Native migration changed projected "+k)
        for k in ("resources","routes","notices","macro","journeys","couriers"):
            if saved["packet"][k]!=old[k]:
                raise ValueError("Native migration changed unrelated "+k)
        if saved["packet"]["physical"]!=p["physical"]:
            raise ValueError("Native migration changed historical physical records")
        return session
    except Exception:
        if session is not None:
            close(session)
        elif not restore_started:
            sim.stop()
        raise
