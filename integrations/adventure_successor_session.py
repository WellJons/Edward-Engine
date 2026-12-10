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
from integrations.adventure_macro import compare_saved_macro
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
        for k in ("resources","routes","notices","journeys","couriers"):
            if saved["packet"][k]!=old[k]:
                raise ValueError("Native migration changed unrelated "+k)
        changed=compare_saved_macro(old["macro"],saved["packet"]["macro"])
        if changed:
            raise ValueError("Native migration changed unrelated "+changed)
        if saved["packet"]["physical"]!=p["physical"]:
            raise ValueError("Native migration changed historical physical records")
        return session
    except Exception:
        if session is not None:
            close(session)
        elif not restore_started:
            sim.stop()
        raise


def seal_transition(world,migrated,projection,*,selection,handoff,inventory,status,reviewer,
                    scope,prior_archive=None):
    """Private link from the former control segment to the new boundary.

    Store this alongside both checkpoints and, if present, the old paired
    Talemate archive. Keep the former archive out of successor narration.
    The receipt retains old inventory and full selected NPC identity and
    emotional state, which otherwise disappear from the active NPC roster.
    """
    from integrations.adventure_talemate_checkpoint import native_journal,validate_session,match_journal_extension
    from integrations.adventure_control_history import KEY,validate_history
    if scope!="synthetic" or projection!=stage_ledger_projection(world,selection=selection,handoff=handoff,
        inventory=inventory,status=status,reviewer=reviewer,scope=scope):
        raise ValueError("Exact reviewed synthetic ledger projection required")
    old,old_log=native_journal(world)
    new,new_log=native_journal(migrated)
    p=projection["packet"]
    ledger=_native_ledger(new)
    if new["player"]!=p["actor"] or new["minute"]!=old["minute"] or old_log!=new_log:
        raise ValueError("Native successor identity, time or journal differs from reviewed projection")
    if new["physical"]!=p["physical"]:
        raise ValueError("Native successor physical history differs from reviewed projection")
    for k in ("clock_minutes","tick","locations","world_facts","story","player_location_id",
              "player_inventory","player_status"):
        if ledger[k]!=p["ledger"][k]:
            raise ValueError("Native successor boundary changed ledger."+k)
    for k in ("resources","routes","notices","journeys","couriers"):
        if old[k]!=new[k]:
            raise ValueError("Native successor boundary changed "+k)
    changed=compare_saved_macro(old["macro"],new["macro"])
    if changed:
        raise ValueError("Native successor boundary changed "+changed)
    validate_history(new["physical"],new["player"],ledger["world_facts"].get(KEY))
    archive=None
    if prior_archive is not None:
        previous=validate_session(prior_archive)
        prior,prior_log=native_journal(previous["world"])
        if prior["player"]!=old["player"] or prior["minute"]>old["minute"]:
            raise ValueError("Former archive belongs to another control segment")
        added=[] if prior_log==old_log else match_journal_extension(prior_log,old_log)
        if any(e["kind"]=="player_action" for e in added):
            raise ValueError("Unarchived former human action before successor transition")
        archive=prior_archive["sha256"]
    receipt={"scope":scope,"former_world":world["sha256"],"successor_world":migrated["sha256"],
        "previous":old["player"],"actor":new["player"],"minute":new["minute"],
        "last_former_entry":old_log[-1]["id"] if old_log else 0,
        "projection":projection["hash"],"handoff":handoff["hash"],"prior_archive":archive,
        "private_retirement":p["receipt"],"private_emotional_state":handoff["packet"]["emotional_state"],
        "status":"private_transition_sealed","publication_allowed":False}
    return {"packet":receipt,"hash":digest(receipt)}

def validate_segment_turn(boundary,migrated,world,turn,*,scope):
    """Validate a new successor-only turn without replaying former actions.

    This is a private archive segment source check. It does not construct
    or publish a cumulative Talemate scene or authorize a later control
    change. The caller must retain and authenticate the transition receipt.
    """
    from integrations.adventure_talemate_checkpoint import native_journal,match_journal_extension
    from integrations.adventure_talemate_scene import checked_turn,_entry
    if (scope!="synthetic" or set(boundary)!={"packet","hash"}
        or digest(boundary["packet"])!=boundary["hash"]
        or boundary["packet"]["status"]!="private_transition_sealed"):
        raise ValueError("Exact successor transition receipt required")
    b=boundary["packet"]
    initial,initial_log=native_journal(migrated)
    p,log=native_journal(world)
    if migrated["sha256"]!=b["successor_world"] or initial["player"]!=b["actor"] or initial["minute"]!=b["minute"]:
        raise ValueError("Exact original successor boundary required")
    added=match_journal_extension(initial_log,log)
    t=checked_turn(turn)
    epochs=(p.get("physical") or {}).get("controller_epochs",[])
    if (p["player"]!=b["actor"] or t["viewer"]!=b["actor"] or p["minute"]!=t["minute"]
        or t["minute"]<b["minute"] or t["action"]["id"]<=b["last_former_entry"]
        or not epochs or epochs[-1]["base"]!=b["former_world"] or epochs[-1]["handoff"]!=b["handoff"]
        or epochs[-1]["successor"]!=b["actor"]):
        raise ValueError("Turn does not belong to successor control segment")
    indexed={e["id"]:e for e in log}
    actions=[_entry(e) for e in log if e["kind"]=="player_action"]
    if not any(_entry(e)==t["action"] for e in added if e["kind"]=="player_action") or not actions or actions[-1]!=t["action"] or any(
        e["id"]>b["last_former_entry"] and e["actor"]!=b["actor"] for e in actions):
        raise ValueError("Invalid successor human action sequence")
    for e in [t["action"],*t["consequences"]]:
        if e["id"] not in indexed or _entry(indexed[e["id"]])!=e:
            raise ValueError("Successor turn differs from native source")
    return {"scope":scope,"transition":boundary["hash"],"turn":turn["hash"],
        "world":world["sha256"],"viewer":b["actor"],"publication_allowed":False}
