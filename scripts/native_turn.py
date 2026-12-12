"""Individual native diagnostic turns. Director-private; no canonical writes.

Propose runs the original Adventure loop on a disposable branch. Approve
uses the existing exact journal projection against the sealed checkpoint.
An approved candidate still needs the original Talemate archive step.
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import json
from pathlib import Path
import sys

from integrations.adventure_turn_review import stage,approve,validate_candidate,validate_approval,WorldContinuationRequiresReview
from integrations.adventure_talemate_checkpoint import validate_session,MAX_SESSION_TURNS
from integrations.adventure_checkpoint import restore,_digest
from scripts.native_session_rehearsal import initial,factory,close,snapshot


class NativeProposalRejected(ValueError):
    """Fixed diagnostic codes only; never export private resolver state."""
    def __init__(self,reason):
        self.code={
            "Physical state requires separately reviewed evidence":"physical_state_requires_review",
            "Unreviewed map change":"map_change_requires_review",
            "Movement not authorized by the player":"movement_not_authorized",
            "Remote NPC cannot directly modify player state":"remote_player_state_forbidden",
            "Reserved authority and causal facts require reviewed resolution":"reserved_facts_forbidden",
            "Invalid elapsed world time":"invalid_elapsed_time",
        }.get(reason,"native_guard_rejected")
        super().__init__("Native proposal rejected; retain previous approved save")


def foreground_context(sim,*,actor=None,approved_route=None,prior_turns=None,training=None,recall_cue="",arc_anchors=(),allow_cast_request=False,combat_before=None):
    """Read native state for the GM only; no new generation or world mutation.

    Shared Astra is still synthetic. Do not pass hidden actor profiles,
    ambitions or secrets through this additional context.
    """
    from integrations.adventure_physical import deceased,player_physical_report,own_physical_report
    w=sim.ledger
    with w.lock:
        actor=actor or w.player_name
        player_turn=actor==w.player_name
        npc=None if player_turn else w.get_npc(actor)
        if not player_turn and npc is None:
            raise ValueError("Resolver actor is not in the native roster")
        location=w.player_location_id if player_turn else npc.location_id
        loc=w.get_location(location)
        remote=location!=w.player_location_id
        result={"location":loc.name if loc is not None else location,
                "present":[{"name":r.name,"role":r.role_summary}
                           for r in sorted(w.npcs_at_location(location),key=lambda r:r.name)
                           if not deceased(w,r.name)],
                "approved_route":approved_route if player_turn else None,
                "acting_actor":actor,"actor_is_player":player_turn}
        if not remote:
            result["player_inventory"]=w.player_inventory
            result["player_capability"]=player_physical_report(w)
        else:
            result["remote_scene"]=True
        if loc is not None:
            result["local_terrain"]={"description":loc.description,
                "affordances":list(loc.affordances)}
        if not player_turn:
            # This is the GM's resolution of an actual NPC turn, not that
            # NPC's decision prompt. Never use Ed's equipment as theirs.
            result.pop("player_inventory",None)
            result["acting_capability"]=own_physical_report(w,actor)
            if allow_cast_request and not remote:result["allow_cast_request"]=True
        if training is not None and player_turn:
            result["resolved_training_exchange"]=training
        if combat_before is not None:
            from integrations.adventure_story_combat import recognized_combat_frame
            frame=recognized_combat_frame(w,viewer=actor,location=location,before=combat_before)
            if frame:result["recognized_combat_frame"]=frame
        if prior_turns is not None and not remote:
            from providers.astra.native_storycraft import encounter_sources
            # The NPC's own earlier visible performances are useful to
            # the GM resolving its current choice. Do not copy previous
            # player attempts or unrelated location history into that role.
            result["prior_visible_encounters"]=encounter_sources(prior_turns,viewer=w.player_name,
                location=w.player_location_id,participants=[r["name"] for r in result["present"]] if player_turn else [actor],
                cue=recall_cue if player_turn else "",actor_only=not player_turn,anchor_refs=arc_anchors)
        return result


def restored_addressed_actor(text,actors,candidates):
    """Match a unique public multiword role or known name, not a hidden ID."""
    import re
    def words(value):
        return re.findall(r"[^\W\d_]+",value.casefold().replace("ё","е"))
    tokens=words(text)
    found=[]
    for actor in actors:
        name=actor["native_name"]
        if name not in candidates or actor["access"]!="same_room":continue
        label=words(actor["public_label"])
        # Short single-word roles are ambiguous. A unique known name may
        # be addressed directly; unknown names never enter this matcher.
        if not label or (len(label)==1 and not actor["name_known"]):continue
        stems=[word[:5] for word in label]
        if any(tokens[i:i+len(stems)] and len(tokens[i:i+len(stems)])==len(stems)
            and all(t.startswith(stem) for t,stem in zip(tokens[i:i+len(stems)],stems))
            for i in range(len(tokens)-len(stems)+1)):
            found.append(name)
    return found[0] if len(set(found))==1 else None


def choose_scene_actor(flow,candidates):
    """Optional director pacing: absent/invalid means use the native scheduler."""
    if not isinstance(flow,dict) or "next_actor" not in flow:return False,None
    name=flow["next_actor"]
    if name is None:return True,None
    if isinstance(name,str) and name in candidates:return True,name
    return False,None


def complete_local_response(sim):
    """One existing native NPC turn before returning control to the player.

    The native play limit is measured in human turns, so it may stop before
    an addressed NPC acts. Do not invent a second human action or double
    schedule an NPC response the engine already produced.
    """
    from integrations.adventure_turn_review import advance_world_step
    from integrations.adventure_physical import deceased
    w=sim.ledger
    log=w.get_narrative_log()
    action=next(e for e in reversed(log) if e["kind"]=="player_action")
    answered={e["actor"] for e in log if e["id"]>action["id"] and e["kind"]=="npc_resolution"
              and e["location_id"]==w.player_location_id}
    if deceased(w,w.player_name):
        return False
    candidates=[r for r in w.npcs_at_location(w.player_location_id)
                if r.tier.value=="hot" and sim.roster.get_live_entity(r.name) is not None
                and not deceased(w,r.name) and r.name not in answered]
    if not candidates:
        return False
    addressed=[r for r in candidates if getattr(r,"directly_addressed",False)]
    inbox=getattr(sim,"_edward_reviewed_observations",None)
    policy=getattr(inbox,"policy",None)
    if isinstance(policy,dict) and isinstance(action.get("text"),str):
        explicit=restored_addressed_actor(action["text"],policy["review"]["packet"]["actors"],
            {r.name for r in candidates})
        if explicit:addressed=[r for r in candidates if r.name==explicit]
    if isinstance(policy,dict):
        model=getattr(sim,"_edward_director_model",None)
        flow=getattr(model,"scene_flow",None)
        selected,name=choose_scene_actor(flow,{r.name for r in candidates})
        if selected:
            if name is None:return False
            advance_world_step(sim,actor=name,scope="synthetic",foreground_response=True)
            return True
    if answered and not addressed:
        return False
    if action.get("location_id",w.player_location_id)!=w.player_location_id:
        # Arrival is a new encounter, not a replay of speech at departure.
        if answered:return False
        advance_world_step(sim,local_initiative=True,story_initiative=True,scope="synthetic")
    elif addressed:
        # A previous bystander response must not consume the actual
        # interlocutor's opportunity. At most one extra local actor.
        actor=min(addressed,key=lambda r:(r.last_active_tick,r.name)).name
        advance_world_step(sim,actor=actor,scope="synthetic",foreground_response=True)
    else:
        advance_world_step(sim,local_initiative=True,scope="synthetic",foreground_response=True)
    return True


def complete_combat_witness_response(sim,training):
    """Allow one actual third-party witness to act before the next decision.

    Only called for an established mechanical exchange with directed witness
    receipts. Do not schedule a crowd, repeat an existing response or make
    a routine conversational turn more expensive. The original actor
    chooses their own reaction; the native resolver owns the consequences.
    """
    if not training or not training.get("witnesses"):
        return False
    from integrations.adventure_turn_review import advance_world_step
    from integrations.adventure_physical import deceased
    w=sim.ledger
    if deceased(w,w.player_name):
        return False
    log=w.get_narrative_log()
    last=next(e["id"] for e in reversed(log) if e["kind"]=="player_action")
    answered={e["actor"] for e in log if e["id"]>last and e["kind"]=="npc_resolution"}
    candidates=[r for r in w.npcs_at_location(w.player_location_id)
        if r.name in training["witnesses"] and r.name not in answered
        and r.tier.value=="hot" and sim.roster.get_live_entity(r.name) is not None
        and not deceased(w,r.name)]
    if not candidates:return False
    actor=min(candidates,key=lambda r:(r.last_active_tick,r.name)).name
    advance_world_step(sim,actor=actor,foreground_response=True,scope="synthetic")
    return True


def propose(action,*,base=None,model_name=None,embedding_model=None,destination=None,preparation=None,
            reviewed_remote_world=None,astra_bridge=None,astra_request=None,story_context_version=0,style_profile=None,arc_anchors=(),combat_catalog=()):
    if type(story_context_version) is not int or story_context_version not in (0,1,2) or (story_context_version and astra_bridge is None):
        raise ValueError("Versioned story context requires Astra")
    if combat_catalog and (astra_bridge is None or story_context_version<2):
        raise ValueError("Authored encounter catalog requires synthetic Astra story play")
    if not isinstance(action,str) or not action.strip() or len(action)>16000:
        raise ValueError("Explicit nonempty human action required")
    if (model_name is None)!=(embedding_model is None):
        raise ValueError("Model and embedding must be configured together")
    from integrations.concordia_local import installed_profile,factories
    if astra_bridge is not None:
        if model_name is not None or not astra_request or preparation is not None or reviewed_remote_world is not None:
            raise ValueError("Astra rehearsal requires exclusive synthetic provider and no private preparations")
        from providers.astra.native_model import profile as astra_profile,make_model
        profile=astra_profile(astra_bridge)
    else:
        if astra_request is not None:raise ValueError("Unexpected Astra request")
        profile={"mode":"fixture"} if model_name is None else installed_profile(model_name,embedding_model)
    model=embedder=None
    actions=[action]
    old=validate_session(base) if base is not None else None
    if old is not None:
        from integrations.adventure_turn_review import model_profile
        if model_profile(old["world"]["packet"])!=profile:
            raise ValueError("Saved model/embedding artifacts differ; explicit migration required")
    if model_name is not None:
        models,embedders=factories(model_name,embedding_model)
        model,embedder=models("diagnostic-world"),embedders("diagnostic-world")
    if astra_bridge is not None:
        model=make_model(astra_bridge,astra_request,scope="synthetic",style_profile=style_profile)
        from examples.adventure.adventure_prefab import default_embedder
        embedder=default_embedder
    if preparation is not None and reviewed_remote_world is not None:
        raise ValueError("Combine private preparations and remote preludes only after explicit qualification")
    if reviewed_remote_world is not None:
        from integrations.adventure_turn_review import stage_autonomous,model_profile
        if old is None:
            raise ValueError("A remote world prelude requires an approved human history")
        prelude=stage_autonomous(reviewed_remote_world,base=old["world"],scope="synthetic")
        if prelude["packet"]["entries"]:
            raise ValueError("Only wholly offscreen native NPC events may be applied")
        if model_profile(reviewed_remote_world["packet"])!=profile:
            raise ValueError("Remote world model/embedding artifacts differ from player session")
    if preparation is not None:
        from integrations.adventure_preparation import validate as validate_preparation
        if old is None or profile!={"mode":"fixture"}:raise ValueError("Preparation requires approved fixture base")
        start_world=validate_preparation(base,preparation)
    else:start_world=reviewed_remote_world if reviewed_remote_world is not None else (old["world"] if old else None)
    if old is not None:
        session=restore(copy.deepcopy(start_world),
            factory=lambda:factory(actions,model=model,embedder=embedder),scope="synthetic")
    else:
        session=initial(actions,model=model,embedder=embedder,story_combat=bool(story_context_version>=2))
    try:
        sim,_,routes,_,_=session
        approved_route=None
        training=None
        combat_before=None
        if astra_bridge is not None and story_context_version>=2:
            from integrations.adventure_story_combat import resolve_counter,combat_baseline
            from integrations.adventure_combat_catalog import resolve_player_exchange
            combat_before=combat_baseline(sim.ledger)
            training=resolve_counter(session,action)
            if training is None:training=resolve_player_exchange(session,action,catalog=combat_catalog)
        if astra_bridge is not None:
            model.bind_foreground_context(lambda actor:foreground_context(sim,actor=actor,approved_route=approved_route,
                prior_turns=(old["turns"] if old else []) if story_context_version>=1 else None,training=training,recall_cue=action,arc_anchors=arc_anchors,combat_before=combat_before))
        before=sim.player_steps_completed
        if before!=(sum(t["packet"]["action"] is not None for t in old["turns"]) if old else 0):
            raise ValueError("Native player-step counter differs from approved human action count")
        before_minute=sim.ledger.clock_minutes
        before_location=sim.ledger.player_location_id
        if destination is not None:
            route=routes.authorize_player_move(action,destination)
            approved_route={"destination":route.destination,"minimum_minutes":route.minutes}
        sim.play(max_steps=before+1,verbose=False)
        if routes.last_rejection:
            raise NativeProposalRejected(routes.last_rejection["reason"])
        if actions or sim.player_steps_completed!=before+1:
            raise ValueError("Expected exactly one completed native human turn")
        if training is not None:
            # The physical exchange is already resolved. Some native
            # dialogue-only turns omit the GM entry; retain the actual
            # mechanical result in the existing scene journal in that case.
            w=sim.ledger;log=w.get_narrative_log()
            last=next(e["id"] for e in reversed(log) if e["kind"]=="player_action")
            if not any(e["id"]>last and e["kind"]=="scene_resolution" for e in log):
                w.append_narrative_entry(kind="scene_resolution",actor=w.player_name,
                    location_id=w.player_location_id,text=training["visible"])
        if astra_bridge is not None:
            if story_context_version>=2:
                complete_story_background(session,origin=before_location,destination=destination,
                    before_minute=before_minute,profile=profile,training=training)
            complete_local_response(sim)
            if story_context_version>=2 and training is not None:
                from integrations.adventure_story_combat import counter_opportunity
                complete_combat_witness_response(sim,training)
                counter_opportunity(session,action,training)
            if story_context_version>=2:
                from integrations.adventure_formation_travel import complete_due_offscreen_arrival
                complete_due_offscreen_arrival(session)
        world=snapshot(session)
        if model_name is not None and installed_profile(model_name,embedding_model)!=profile:
            raise ValueError("Local model artifacts changed during speculative turn")
        world["packet"]["diagnostic_model_mode"]=profile["mode"]
        world["packet"]["diagnostic_model_profile"]=profile
        world["sha256"]=_digest(world["packet"])
        return stage(world,base=base,action=action,scope="synthetic",preparation=preparation)
    finally:
        close(session)


def story_checkpoint(session,profile):
    world=snapshot(session)
    world["packet"]["diagnostic_model_mode"]=profile["mode"]
    world["packet"]["diagnostic_model_profile"]=profile
    world["sha256"]=_digest(world["packet"])
    return world


def complete_story_background(session,*,origin,destination,before_minute,profile,training=None):
    """Offer one native background step after real elapsed time.

    The existing route policy is unchanged. For stationary activities use
    a conservative 30-minute threshold, not guessed words such as "sleep".
    Never add a background model step during a mechanical combat exchange
    or before a directed local response. Fair native ordering still decides.
    """
    if training is not None:
        return False
    if destination is not None:
        return complete_travel_background(session,origin=origin,destination=destination,
            before_minute=before_minute,profile=profile)
    from integrations.adventure_physical import deceased
    sim=session[0];w=sim.ledger
    if (w.player_location_id!=origin or w.clock_minutes-before_minute<30
        or deceased(w,w.player_name) or local_addressed(sim)):
        return False
    binding=getattr(w,"_edward_route_binding",None)
    physical=getattr(binding,"physical",None)
    if physical is not None and any(a.target==w.player_name and a.id not in physical._reactions
        and before_minute<=a.minute<=w.clock_minutes for a in physical._attempts.values()):
        return False
    return complete_remote_story_step(session,profile=profile)


def complete_travel_background(session,*,origin,destination,before_minute,profile):
    """Use one real background actor after a completed substantial route leg.

    No artificial time jump, no extra action for a failed or short journey,
    no duplicated player input. Native urgent local cues retain priority.
    The whole candidate (including the arrival) remains disposable.
    """
    from integrations.adventure_physical import deceased
    w=session[0].ledger
    if (destination is None or origin==destination or w.player_location_id!=destination
        or w.clock_minutes-before_minute<15 or deceased(w,w.player_name)):
        return False
    return complete_remote_story_step(session,profile=profile)


def complete_remote_story_step(session,*,base_world=None,profile):
    """At most one eligible native WARM action before a local story beat.

    Reuse native fairness and the existing autonomous checkpoint validator.
    This is a speculative SYNTHETIC step within the same request/budget,
    not a separately published turn or a second scheduling system.
    """
    from integrations.adventure_world_initiative import opportunities
    from integrations.adventure_turn_review import advance_world_step,stage_autonomous
    sim=session[0]
    options=opportunities(sim,scope="synthetic",limit=1)
    if not options or options[0]["kind"]!="remote_initiative":
        return False
    actor=options[0]["actor"]
    if base_world is None:
        base_world=story_checkpoint(session,profile)
    # The selected remote actor may already have a genuine delivered
    # political/crisis report. Use that actor's existing decision, not a
    # separate model call or an omniscient news feed.
    from integrations.adventure_regional_response import opportunities as report_opportunities,respond_in_session
    reports=report_opportunities(session,scope="synthetic",actor_filter=actor)
    if reports:
        report=reports[0]
        respond_in_session(session,recipient=report["recipient"],message_id=report["message_id"],
            report_hash=report["report_hash"],reviewer="Native synthetic story response",scope="synthetic")
    else:
        from integrations.adventure_military import prepare_selected_commander
        command=prepare_selected_commander(session,actor) if profile.get("mode")=="astra_shared_synthetic" else False
        if command:advance_world_step(sim,actor=actor,military_initiative=True,scope="synthetic")
        else:advance_world_step(sim,actor=actor,scope="synthetic")
    interim=story_checkpoint(session,profile)
    # The original validator checks exact journal extension, elapsed time,
    # player identity/location/inventory/status and no extra human action.
    # Do not silently hide a new locally observable event or a terminal
    # protagonist transition merely because a remote turn triggered it.
    raw=stage_autonomous(interim,base=base_world,scope="synthetic")["packet"]
    from integrations.adventure_turn_review import _player_death
    if raw["entries"] or _player_death(interim["packet"]):
        raise WorldContinuationRequiresReview("specialist_review_required")
    return True


def local_addressed(sim):
    """Existing native directed encounter flag, not a new conversation tracker."""
    from integrations.adventure_physical import deceased
    w=sim.ledger
    return {r.name for r in w.npcs_at_location(w.player_location_id)
        if r.tier.value=="hot" and getattr(r,"directly_addressed",False)
        and sim.roster.get_live_entity(r.name) is not None and not deceased(w,r.name)}


def complete_npc_exchange(sim,*,actor,previous_addresses,after_id):
    """One real response to a newly directed native local NPC exchange.

    Only used during an explicitly requested world continuation. Existing
    pending actors from an earlier player question are not evidence of a
    new exchange. No recursive chain and no invented player input.
    """
    from integrations.adventure_turn_review import advance_world_step
    from integrations.adventure_physical import deceased
    w=sim.ledger
    if deceased(w,w.player_name):return False
    current=local_addressed(sim)-set(previous_addresses)-{actor}
    if not current:return False
    # The current speaker must actually have completed a local action.
    events=[e for e in w.get_narrative_log() if e["id"]>after_id
        and e["location_id"]==w.player_location_id and e["kind"]=="npc_resolution"]
    if not any(e["actor"]==actor for e in events):return False
    current-={e["actor"] for e in events}
    # A pending physical player reaction takes precedence.
    binding=getattr(w,"_edward_route_binding",None)
    physical=getattr(binding,"physical",None)
    if physical is not None and any(a.target==w.player_name and a.minute==w.clock_minutes
        and a.id not in physical._reactions for a in physical._attempts.values()):
        return False
    if not current:return False
    target=min(current,key=lambda name:(w.get_npc(name).last_active_tick,name))
    advance_world_step(sim,actor=target,story_initiative=True,scope="synthetic")
    return True


def propose_astra_world(*,base,astra_bridge,astra_request,style_profile=None,arc_anchors=()):
    """Explicit local world step, no dummy player action and no new engine.

    A fairly scheduled remote initiative may precede the local beat.
    Publish only the local outcome, atomically with the resulting world.
    Never skip a player decision or invent a reply to offscreen-only time.
    """
    from providers.astra.native_model import profile,make_model
    from examples.adventure.adventure_prefab import default_embedder
    from integrations.adventure_turn_review import model_profile,advance_world_step,stage_world_turn
    from integrations.adventure_physical import deceased
    old=validate_session(base)
    from integrations.adventure_story_combat import pending_counter
    if pending_counter(old["world"]["packet"]) or old["turns"][-1]["packet"].get("boundary")=="player_decision":
        raise WorldContinuationRequiresReview("player_decision_required")
    p=profile(astra_bridge)
    if model_profile(old["world"]["packet"])!=p:
        raise ValueError("Saved model profile differs")
    model=make_model(astra_bridge,astra_request,scope="synthetic",style_profile=style_profile)
    session=restore(copy.deepcopy(old["world"]),factory=lambda:factory([],model=model,embedder=default_embedder),scope="synthetic")
    try:
        sim=session[0];w=sim.ledger
        from integrations.adventure_story_combat import combat_baseline
        combat_before=combat_baseline(w)
        model.bind_foreground_context(lambda actor:foreground_context(sim,actor=actor,prior_turns=old["turns"],arc_anchors=arc_anchors,combat_before=combat_before))
        if deceased(w,w.player_name) or not any(
            r.tier.value=="hot" and sim.roster.get_live_entity(r.name) is not None
            and not deceased(w,r.name) for r in w.npcs_at_location(w.player_location_id)):
            raise WorldContinuationRequiresReview("specialist_review_required")
        # Local salient/addressed work retains priority. Background activity
        # can win only through the existing native HOT/WARM ordering.
        # With no local encounter, this publication path remains blocked.
        complete_remote_story_step(session,base_world=old["world"],profile=p)
        from integrations.adventure_turn_review import next_local_initiative
        from integrations.adventure_military import prepare_selected_commander
        actor=next_local_initiative(sim,scope="synthetic")
        before_addresses=local_addressed(sim)
        last_id=max((e["id"] for e in w.get_narrative_log()),default=0)
        military=prepare_selected_commander(session,actor)
        # New-person requests are permitted only on a local ordinary story
        # initiative, where the source receipt is captured as optional.
        # Remote and military turns must not create an unhandled spawn delta.
        model.bind_foreground_context(lambda actor:foreground_context(sim,actor=actor,
            prior_turns=old["turns"],arc_anchors=arc_anchors,allow_cast_request=not military,combat_before=combat_before))
        if military:
            advance_world_step(sim,actor=actor,military_initiative=True,scope="synthetic")
        else:
            advance_world_step(sim,actor=actor,story_initiative=True,scope="synthetic")
        complete_npc_exchange(sim,actor=actor,previous_addresses=before_addresses,after_id=last_id)
        from integrations.adventure_formation_travel import complete_due_offscreen_arrival
        complete_due_offscreen_arrival(session)
        world=snapshot(session)
        world["packet"]["diagnostic_model_mode"]=p["mode"]
        world["packet"]["diagnostic_model_profile"]=p
        world["sha256"]=_digest(world["packet"])
        return stage_world_turn(world,base=base,scope="synthetic")
    finally:
        close(session)


def propose_world(*,base,preparation=None,model_name=None,embedding_model=None):
    """One bounded world initiative, not another human input.

    Urgent work retains its review boundary. Nonurgent private work
    remains pending while an eligible visible scene can proceed.
    """
    from integrations.adventure_agenda import stage_next
    from integrations.adventure_turn_review import stage_world_turn,model_profile
    old=validate_session(base)
    if (model_name is None)!=(embedding_model is None):raise ValueError("Model and embedding must be configured together")
    from integrations.concordia_local import installed_profile,factories
    profile={"mode":"fixture"} if model_name is None else installed_profile(model_name,embedding_model)
    if model_profile(old["world"]["packet"])!=profile:
        raise ValueError("Saved model/embedding artifacts differ; explicit migration required")
    if preparation is not None and model_name is not None:
        raise ValueError("Private preparation remains fixture-only")
    if old["turns"][-1]["packet"].get("boundary")=="player_decision":
        raise WorldContinuationRequiresReview("player_decision_required")
    from integrations.adventure_preparation import validate as validate_preparation
    start_world=validate_preparation(base,preparation) if preparation is not None else old["world"]
    kwargs={}
    if model_name is not None:
        models,embedders=factories(model_name,embedding_model)
        # Same pinned native factory as an explicit player turn; the empty
        # input list is a guard against requesting any human action.
        kwargs={"local_profile":profile,"factory":lambda:factory([],model=models("diagnostic-world"),embedder=embedders("diagnostic-world"))}
    result=stage_next(start_world,boundary="continue_world",
        reviewer="fixture world proposal, not approval" if model_name is None else "Local model world proposal, not approval",
        scope="synthetic",visible_continuation=True,**kwargs)["packet"]
    if model_name is not None and installed_profile(model_name,embedding_model)!=profile:
        raise ValueError("Local model artifacts changed during speculative turn")
    if result.get("kind")=="local_initiative":raw=result["result"]["candidate"]
    elif result.get("kind")=="commander_initiative":raw=result["result"]["packet"]["candidate"]
    else:raise WorldContinuationRequiresReview("specialist_review_required")
    return stage_world_turn(raw["packet"]["world"],base=base,scope="synthetic",preparation=preparation)

def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_new(path,value):
    # Exclusive creation; never replace the approved save or another draft.
    raw=json.dumps(value,ensure_ascii=False,allow_nan=False)
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("x",encoding="utf-8") as f:
        f.write(raw)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("propose")
    p.add_argument("--action",required=True)
    p.add_argument("--destination")
    p.add_argument("--base")
    p.add_argument("--out",required=True)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fixture",action="store_true")
    mode.add_argument("--model")
    p.add_argument("--embedding-model")
    a=sub.add_parser("approve")
    a.add_argument("--candidate",required=True)
    a.add_argument("--base")
    a.add_argument("--world-hash",required=True)
    a.add_argument("--entry",action="append",required=True,help="Exact entry ID:SHA256")
    a.add_argument("--evidence",required=True)
    a.add_argument("--out",required=True)
    e=sub.add_parser("export-reviewed")
    e.add_argument("--candidate",required=True)
    e.add_argument("--approval",required=True)
    e.add_argument("--base")
    e.add_argument("--out",required=True)
    e.add_argument("--with-history",action="store_true")
    args=parser.parse_args()
    base=read(args.base) if args.base else None
    if args.command=="propose":
        if args.fixture and args.embedding_model:
            parser.error("Fixture mode uses its own deterministic embeddings")
        if not args.fixture and not args.embedding_model:
            parser.error("Real local model requires embedding model")
        with contextlib.redirect_stdout(sys.stderr):
            candidate=propose(args.action,base=base,model_name=args.model,
                              embedding_model=args.embedding_model,destination=args.destination)
        write_new(args.out,candidate)
        p=validate_candidate(candidate,base)
        print(json.dumps({"status":"needs_director_review","candidate":candidate["sha256"],
                          "world_hash":p["world"]["sha256"],"entries":p["entries"]},
                         ensure_ascii=False))
    elif args.command=="export-reviewed":
        review=validate_approval(read(args.candidate),read(args.approval),base)
        if args.with_history:
            from integrations.adventure_narrative_context import export_context
            output=export_context(read(args.candidate),read(args.approval),base=base)
        else:
            output=review["turn"]
        write_new(args.out,output)
        print(json.dumps({"status":"reviewed_visible_turn_exported","hash":review["turn"]["hash"]}))
    else:
        entries={}
        for item in args.entry:
            ident,sep,h=item.partition(":")
            if not sep or not ident.isdecimal() or int(ident) in entries:
                parser.error("Use unique ID:SHA256 entries")
            entries[int(ident)]=h
        result=approve(read(args.candidate),base=base,reviewed_hashes=entries,
                       world_hash=args.world_hash,evidence=args.evidence,scope="synthetic")
        write_new(args.out,result)
        print(json.dumps({"status":"approved_not_archived","approval":result["sha256"]}))


if __name__=="__main__":
    main()
