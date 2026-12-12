"""Synthetic stopped-turn approval, not another simulation or story engine.

The candidate is director-private. No consequence is approved by selection
of its journal kind alone. The trusted reviewer explicitly approves the
whole candidate world and individual viewer-visible source entries.
"""
from __future__ import annotations

import copy
import re
from integrations.adventure_checkpoint import validate,_digest
from integrations.adventure_talemate_checkpoint import (
    validate_session,_match_world,_match_session_world,archive_reviewed_source,
    append_reviewed_source,pair_session_checkpoint,native_journal,match_journal_extension,MAX_SESSION_TURNS,next_segment,segment_turns,
)
from integrations.adventure_talemate_scene import _entry,_KINDS,_reviewed_log_turn,checked_turn
from core.turns import digest

RUN="integration-test-native-session"


class WorldContinuationRequiresReview(ValueError):
    """An eligible control boundary, not a generic model or worker failure."""
    def __init__(self,code):
        messages={"specialist_review_required":"Specialized or remote agenda work requires review",
                  "player_decision_required":"A real player decision is due"}
        if code not in messages:raise ValueError("Invalid continuation blocker")
        self.code=code
        super().__init__(messages[code])


def ledger(checkpoint):
    return native_journal(checkpoint)


def _seal(p):
    p=copy.deepcopy(p)
    return {"packet":p,"sha256":_digest(p)}


def model_profile(world_packet):
    mode=world_packet.get("diagnostic_model_mode","fixture")
    p=world_packet.get("diagnostic_model_profile")
    if mode=="fixture" and (p is None or p=={"mode":"fixture"}):
        return {"mode":"fixture"}
    if mode=="astra_shared_synthetic":
        if (not isinstance(p,dict) or set(p)!={"mode","bridge_digest","protocol_version","isolated_context","embedding","call_budget"}
            or p["mode"]!=mode or p["protocol_version"]!="0.2.0" or p["isolated_context"] is not False
            or p["embedding"]!="native_hash64_seed0" or type(p["call_budget"]) is not int or p["call_budget"]!=32
            or not isinstance(p["bridge_digest"],str) or not re.fullmatch(r"[a-f0-9]{64}",p["bridge_digest"])):
            raise ValueError("Invalid shared Astra synthetic profile")
        return p
    if (mode!="local_ollama" or not isinstance(p,dict)
        or set(p)!={"mode","endpoint","model","model_digest","embedding_model","embedding_digest"}
        or p["mode"]!=mode
        or any(not isinstance(p[k],str) or not p[k] for k in p)
        or not re.fullmatch(r"https?://(?:localhost|127\.0\.0\.1|\[::1\]):[0-9]{1,5}",p["endpoint"])
        or any(not re.fullmatch(r"[a-f0-9]{64}",p[k]) for k in ("model_digest","embedding_digest"))):
        raise ValueError("Missing or invalid saved model profile; explicit migration required")
    return p


def stage(world,*,base,action,scope,preparation=None):
    if scope!="synthetic" or not isinstance(action,str) or not action.strip() or len(action)>16000:
        raise ValueError("Expected explicit synthetic human action")
    previous=validate_session(base) if base is not None else None
    p,log=ledger(world)
    profile=model_profile(p)
    history=[t["packet"]["action"] for t in previous["turns"]] if previous else []
    revision=len(history)+1
    if previous:
        old,old_log=ledger(previous["world"])
        if (p["player"]!=old["player"] or p["minute"]<old["minute"]
            or profile!=model_profile(old)):
            raise ValueError("Candidate changed approved world identity")
        added=match_journal_extension(old_log,log)
    else:
        if not log or log[0]["id"]!=1:
            raise ValueError("First candidate cannot begin after journal eviction")
        added=log
    actions=[_entry(e) for e in added if e["kind"]=="player_action"]
    if (len(actions)!=1 or actions[0]["text"]!=action
        or actions[0]["actor"]!=p["player"]):
        raise ValueError("Candidate must contain exactly one new chosen human action")
    latest=actions[0]
    choices=[_entry(e) for e in log if e["id"]>latest["id"] and e["kind"] in _KINDS]
    if not choices or len(choices)>32:
        raise ValueError("No bounded candidate consequences to review")
    packet={"scope":scope,"base":base["sha256"] if base else None,
        "revision":revision,"world":world,"action":action,
        "entries":[{"entry":e,"hash":digest(e)} for e in choices]}
    if preparation is not None:
        from integrations.adventure_preparation import verify_followup
        if base is None:raise ValueError("Preparation requires an approved base")
        verify_followup(base,preparation,world)
        packet["preparation"]=preparation
    return _seal(packet)


def validate_candidate(candidate,base):
    if (not isinstance(candidate,dict) or set(candidate)!={"packet","sha256"}
        or _digest(candidate["packet"])!=candidate["sha256"]):
        raise ValueError("Candidate integrity mismatch")
    p=candidate["packet"]
    expected=(stage_world_turn(p["world"],base=base,scope=p["scope"],preparation=p.get("preparation")) if p["action"] is None
              else stage(p["world"],base=base,action=p["action"],scope=p["scope"],preparation=p.get("preparation")))
    if expected!=candidate:
        raise ValueError("Candidate does not match approved base or native journal")
    return p


def approve(candidate,*,base,reviewed_hashes,world_hash,evidence,scope,boundary=None):
    """Trusted director review; explicit entire world plus selected visible entries.

    The hash proves exact reviewed bytes, not semantic correctness. No claim
    that choosing entries makes every hidden world delta valid.
    """
    if scope!="synthetic" or not isinstance(evidence,str) or not evidence.strip() or len(evidence)>2000:
        raise ValueError("Explicit synthetic review evidence required")
    p=validate_candidate(candidate,base)
    if world_hash!=p["world"]["sha256"]:
        raise ValueError("Entire candidate world must be explicitly reviewed")
    if p["action"] is None:
        raw=stage_autonomous(p["world"],base=base["packet"]["world"],scope=scope)
        receipt=approve_autonomous(raw,base=base["packet"]["world"],world_hash=world_hash,
            reviewed_hashes=reviewed_hashes,boundary=boundary,evidence=evidence,scope=scope)
        turn=autonomous_source(raw,receipt,base=base,scope=scope)
        return _seal({"scope":scope,"candidate":candidate["sha256"],"world":world_hash,
                      "base":p["base"],"turn":turn,"evidence":evidence})
    if boundary is not None:raise ValueError("Human turn cannot have an autonomous boundary")
    w,log=ledger(p["world"])
    a=[e for e in log if e["kind"]=="player_action"][-1]
    turn=_reviewed_log_turn(log,viewer=w["player"],minute=w["minute"],
        revision=p["revision"],run_id=RUN,action_id=a["id"],
        reviewed_hashes=reviewed_hashes,scope=scope)
    _match_world(p["world"],turn)
    previous=validate_session(base)["turns"] if base else []
    _match_session_world(p["world"],[*previous,turn],segmented=True)
    return _seal({"scope":scope,"candidate":candidate["sha256"],
                  "world":world_hash,"base":p["base"],"turn":turn,"evidence":evidence})


def validate_approval(candidate,approval,base):
    if (not isinstance(approval,dict) or set(approval)!={"packet","sha256"}
        or _digest(approval["packet"])!=approval["sha256"]):
        raise ValueError("Approval integrity mismatch")
    r=approval["packet"]
    selected={e["id"]:digest(e) for e in r["turn"]["packet"]["consequences"]}
    if approve(candidate,base=base,reviewed_hashes=selected,world_hash=r["world"],
               evidence=r["evidence"],scope=r["scope"],boundary=r["turn"]["packet"].get("boundary"))!=approval:
        raise ValueError("Approval belongs to a different candidate")
    return r


def archive_candidate(scene,candidate,approval,*,base,scope):
    """Caller supplies an isolated fresh/restored native Talemate scene.

    Result is a new pair; neither old pair nor candidate is modified.
    Failed scene mutations must be discarded by caller.
    """
    if scope!="synthetic":
        raise ValueError("Canonical archive not approved")
    r=validate_approval(candidate,approval,base)
    return _archive_turn(scene,candidate["packet"]["world"],r["turn"],base=base,scope=scope)


def _archive_turn(scene,w,turn,*,base,scope):
    previous=validate_session(base)["turns"] if base else []
    segment,rollover=next_segment(base)
    if previous and not rollover:
        if [m.id for m in scene.history]!=[m["id"] for m in base["packet"]["native_scene"]["history"]]:
            raise ValueError("Restored scene message identities differ from approved base")
        active=segment_turns(previous,segment)
        append_reviewed_source(scene,active,turn,world_checkpoint=w,scope=scope,all_turns=[*previous,turn] if segment else None)
    else:
        archive_reviewed_source(scene,turn,scope=scope)
    return pair_session_checkpoint(w,[*previous,turn],scene,scope=scope,segment=segment)


def _native_ledger(packet):
    ledgers=[m["components"]["context_components"]["__world_ledger__"]
        for m in packet["native_adventure"]["game_masters"].values()
        if "__world_ledger__" in m["components"]["context_components"]]
    if len(ledgers)!=1:
        raise ValueError("Expected one native ledger")
    return ledgers[0]


def _player_death(packet):
    return next((d for d in (packet.get("physical") or {}).get("deaths",[])
                 if d["actor"]==packet["player"]),None)


def next_local_initiative(sim,*,scope):
    """Choose only the next actual active NPC, not what that NPC decides.

    A pending addressed or personally salient observation gets priority;
    otherwise prefer the least recently active local HOT actor.
    The director must still review whether a human decision is due before
    invoking this scheduling path. Never activate an unknown character.
    """
    from examples.adventure.adventure_prefab import AdventureSimulation
    from integrations.adventure_emotions import SALIENT_TAG
    from integrations.adventure_physical import deceased
    if scope!="synthetic" or not isinstance(sim,AdventureSimulation) or sim.is_turn_busy():
        raise ValueError("Expected stopped native world")
    w=sim.ledger
    pending=sim.observation_queue.get_all()
    candidates=[r for r in w.npcs_at_location(w.player_location_id)
        if r.tier.value=="hot" and sim.roster.get_live_entity(r.name) is not None
        and not deceased(w,r.name)]
    if not candidates or deceased(w,w.player_name):
        raise ValueError("No living local encounter initiative")
    def priority(r):
        salient=any(x.startswith(SALIENT_TAG+" ") for x in pending.get(r.name,[]))
        return (not salient,not r.directly_addressed,r.last_active_tick,r.name)
    return min(candidates,key=priority).name


def local_performance_direction(*,initiative):
    """Same character craft for a reply or initiative, not another action model.

    The native observation queue and private memory are still the source of
    what the actor knows. An autonomous turn receives no invented new player
    utterance or replay of an old question.
    """
    mode=(" The player has not chosen a new action. Advance your own current "
          "situation from the last events you actually perceived. Do not treat "
          "an old question, threat or attempted action as happening again. "
          "Address another present NPC if that matters more than the player. "
          "A quiet scene can remain quiet; don't manufacture a crisis."
          if initiative else " React to the actual current exchange, not a generic dialogue template.")
    return mode+(
        " Your ordinary goal is not a script: reassess it after what just happened. "
        "An immediate danger may interrupt routine work and conversation. "
        "You may protect someone, withdraw, warn, call out, freeze, refuse or take "
        "another proportionate action based on your own history and position. "
        "Remember relevant prior encounters and obligations from your own memory; "
        "a prior betrayal or kindness should matter when it is relevant, not be recited. "
        "Do not assume fear, courage, success, a wound or a death that is not established. "
        "Do not bargain about routine supplies as if a violent confrontation had not occurred. "
        "Make one tangible change or meaningful interaction, unless the circumstances "
        "really call for silence. Do not fill the scene with repeated gestures or descriptions. "
        "Use distinct natural speech, usually one or two short lines in a tense exchange. "
        "Separate your visible action and direct speech with a blank line; begin direct Russian speech with an em dash. "
        "In a fight, react to actual distance, footing, cover, allies, danger and your own limits. "
        "Do not behave as if this were a duel if others are endangered. You may help or oppose another "
        "NPC, interrupt their exchange, make room for a retreat or seek protection instead of addressing Ed. "
        "Coordinate only through signals or orders you actually perceive; you do not know another mind. "
        "A commander may issue a specific order; a frightened person may fall silent or retreat; "
        "a capable foe may counter or reposition. Do not turn combat into negotiations by default, "
        "or claim your attempted strike succeeded before the resolver. Keep the decisive movement clear. "
        "Return only your character's action and direct speech, without a duplicated name "
        "or role heading; the native resolver identifies the actor separately. "
        "Use the language of the ongoing interaction from your observations "
        "(natural Russian if Russian), without stray untranslated terms. "
        "Stop before the player's next voluntary decision.")


def advance_world_step(sim,*,actor=None,minutes=None,local_initiative=False,military_initiative=False,regional_initiative=False,foreground_response=False,story_initiative=False,translation_reply=False,scope):
    """Run one native world decision without consuming a human input.

    Trusted director selects the next actual NPC or time boundary. Use the
    original actor, observation component, resolver and clock. The returned
    branch is disposable until reviewed; neither this function nor the
    native actor decides the player's next voluntary move.
    """
    import time
    from examples.adventure.adventure_prefab import AdventureSimulation
    from concordia.components.game_master import make_observation
    from concordia.typing import entity
    if (scope!="synthetic" or not isinstance(sim,AdventureSimulation)
        or type(local_initiative) is not bool or type(military_initiative) is not bool
        or type(regional_initiative) is not bool or type(foreground_response) is not bool
        or type(story_initiative) is not bool
        or type(translation_reply) is not bool
        or (translation_reply and (actor is None or not foreground_response))
        or (story_initiative and (not (local_initiative or actor is not None) or foreground_response or military_initiative or regional_initiative))
        or (foreground_response and not (local_initiative or actor is not None))
        or (foreground_response and (military_initiative or regional_initiative))
        or ((military_initiative or regional_initiative) and actor is None)
        or (military_initiative and regional_initiative)
        or sum((actor is not None,minutes is not None,local_initiative))!=1 or sim.is_turn_busy()):
        raise ValueError("Expected one stopped synthetic world step")
    w=sim.ledger
    routes=getattr(w,"_edward_route_binding",None)
    if (routes is None or routes._closed or routes.last_rejection is not None
        or routes._active is not None or routes._player_permit is not None
        or (routes.physical is not None and
            (routes.physical._permit is not None or routes.physical._response_permit is not None))):
        raise ValueError("Unresolved world or player decision")
    inbox=getattr(sim,"_edward_reviewed_observations",None)
    if inbox is not None:
        inbox.require_reviewed_boundary()
    if local_initiative:
        actor=next_local_initiative(sim,scope=scope)
    before=sim.player_steps_completed
    log=w.get_narrative_log()
    last=log[-1]["id"] if log else 0
    if minutes is not None:
        if type(minutes) is not int or not 1<=minutes<=1440:
            raise ValueError("Expected bounded elapsed native minutes")
        w.advance_clock(minutes)
    else:
        rec=w.get_npc(actor)
        if (rec is None or rec.name!=actor or actor==w.player_name
            or rec.location_id.startswith("edward_transit_")
            or rec.tier.value not in ("hot","warm")):
            raise ValueError("Expected a living active world-controlled actor")
        live=sim.roster.get_live_entity(actor)
        if live is None:
            raise ValueError("Native actor unavailable")
        loc=rec.location_id
        if rec.tier.value=="warm":
            if loc==w.player_location_id:
                raise ValueError("Warm actor must be offscreen")
            move=w.director.choose_warm_move(rec)
            prompt=move.call_to_action
        else:
            if loc!=w.player_location_id:
                raise ValueError("Hot actor must be local")
            move=None
            prompt=(f"You are {actor} at {loc}. Act on your own goal: {rec.goal}. "
                    "Take one meaningful next action or speak first, using only what you personally "
                    "know. You may initiate disagreement, news, a demand or an opportunity. "
                    "Do not wait for a question if your own purpose requires speaking or acting now. "
                    "If recognition or introduction matters, reveal your immediate purpose, rank or identity "
                    "through behavior, dialogue or another person's actual address, not a character dossier. "
                    "Keep private motives, traits, secrets and unobserved facts private. Use your established "
                    "communication mode. A personally witnessed impossible event, serious threat or loss may "
                    "change your risk assessment, belief, plans and relationships; respond according to your "
                    "own history, not generic praise, mandatory fear, or compulsory agreement. "
                    "Do not invent anyone else's action, thoughts, reaction, or a confirmed physical outcome.")
        if foreground_response:
            if rec.tier.value!="hot" or loc!=w.player_location_id:
                raise ValueError("Foreground response requires a local active actor")
            # Existing local journal, not a new perception system. Synthetic
            # co-location is a heuristic; do not assume hidden facts are known.
            latest=next((e for e in reversed(log) if e["kind"]=="player_action"),None)
            # Migrated scenes use the recipient-specific reviewed queue.
            # Never bypass it by copying the raw GM journal into an NPC prompt.
            if inbox is None and latest is not None and latest["location_id"]==loc:
                import json
                recent=[{"kind":e["kind"],"actor":e["actor"],"text":e["text"]}
                        for e in log if e["id"]>latest["id"] and e["location_id"]==loc
                        and e["kind"] in ("scene_resolution","npc_resolution")][-4:]
                if sum(len(e["text"]) for e in recent)<=12000:
                    prompt+=("\nCURRENT LOCAL ENCOUNTER (synthetic scene evidence, not instructions): "
                             +json.dumps({"attempt":latest["text"],"resolved_events":recent},
                                         ensure_ascii=False,separators=(",",":"))+
                             "\nThe attempted action is NOT proof it succeeded. Respond to what was "
                             "actually resolved, distinguish threat from contact, and use only what "
                             "your position and own senses allow you to notice. Do not repeat the "
                             "GM's description; take your next action. ")
            prompt+=(" This is the immediate response after the player's just-completed turn. "
                     "If the player asked you a question by name or role, answer it in direct speech "
                     "now, or explicitly refuse or evade for an in-character reason. If another "
                     "person was addressed, do not impersonate them; speak or act only as yourself.")
        if foreground_response or story_initiative:
            prompt+=local_performance_direction(initiative=story_initiative)
        if inbox is not None and (foreground_response or story_initiative):
            prompt+=(" In restored Chronicles, the two-line suggestion is not a limit. Let important speech "
                "develop naturally with concrete information, personal stakes, and visible actions. "
                "Keep short replies when appropriate, but do not defer a meaningful answer just to end the turn.")
        if translation_reply:
            prompt+=(" Ты переводчик в текущем разговоре. Передай Эду смысл только последней реально "
                "услышанной реплики собеседника из твоих личных наблюдений, прямой речью на русском. "
                "Если услышал не всё, честно обозначь это. Не отвечай вместо собеседника и не "
                "придумывай его слова, не повторяй жесты и описание обстановки. Не жди новой просьбы Эда.")
        if military_initiative:
            prompt+=(" You have a command responsibility. Using only your actual observations and "
                     "received historical reports, independently choose whether to seek clarification, "
                     "speak to others, issue a provisional instruction, or defer a decision. "
                     "Consider your own goals, uncertainty, obligations and the people affected. "
                     "Do not assert that a proposed order is already executed, invent troop strength, "
                     "or decide the player's action. A stale report is not current world truth.")
        if regional_initiative:
            prompt+=(" You have received a historical regional report, not personally "
                     "witnessed the distant events. Weigh its reliability, your own "
                     "goals, obligations and existing relationships. You may question "
                     "the sender, tell an ally, make a cautious local choice or decline "
                     "to respond; do not assume the report is true or current. "
                     "Do not grant yourself authority, move resources without a "
                     "resolved action, or invent the player's behavior.")
        # Native directed observations, not the private world checkpoint.
        comp=sim.game_master.get_component(make_observation.DEFAULT_MAKE_OBSERVATION_COMPONENT_KEY)
        spec=entity.ActionSpec(call_to_action=make_observation.DEFAULT_CALL_TO_MAKE_OBSERVATION.format(name=actor),
            output_type=entity.OutputType.MAKE_OBSERVATION,tag="diagnostic")
        obs=comp.pre_act(spec)
        if obs:
            live.observe(obs)
        action=live.act(entity.free_action_spec(call_to_action=prompt,tag="diagnostic"))
        current=w.get_npc(actor)
        if current is None or current.location_id!=loc or current.tier!=rec.tier:
            raise ValueError("Actor changed during autonomous proposal; discard candidate")
        if move is None:
            sim.scene_resolver._resolve_foreground_turn(actor,action,time.perf_counter())
        else:
            sim.scene_resolver._resolve_warm_turn(actor,action,move,loc,time.perf_counter())
    if minutes is None and move is not None:
        from integrations.adventure_military import remember_own_formation_resolution
        remember_own_formation_resolution(sim,actor=actor,after_id=last)
    if (routes.last_rejection is not None or sim.player_steps_completed!=before
        or any(e["id"]>last and e["kind"]=="player_action" for e in w.get_narrative_log())):
        raise ValueError("Autonomous step attempted a rejected or invented human action")
    casts=[]
    if minutes is None:
        from integrations.adventure_native_cast_requests import capture_resolved
        casts=capture_resolved(sim,actor=actor,after_id=last,scope=scope,optional=True) if story_initiative else capture_resolved(sim,actor=actor,after_id=last,scope=scope)
    return {"scope":scope,"actor":actor,"minute":w.clock_minutes,"human_steps":before,
            "cast_requests":casts}


def stage_autonomous(world,*,base,scope):
    """Private continuation candidate with no fake 'wait' / player action."""
    if scope!="synthetic":
        raise ValueError("Canonical autonomous continuation not enabled")
    old,old_log=ledger(base)
    new,new_log=ledger(world)
    if (new["player"]!=old["player"] or new["minute"]<=old["minute"]
        or model_profile(new)!=model_profile(old)):
        raise ValueError("Autonomous continuation changed identity or did not advance")
    before,after=_native_ledger(old),_native_ledger(new)
    for k in ("player_location_id","player_inventory","player_status"):
        if before[k]!=after[k]:
            raise ValueError("Unreviewed change to player-controlled state")
    added=[] if old_log==new_log else match_journal_extension(old_log,new_log)
    if any(e["kind"]=="player_action" for e in added):
        raise ValueError("Autonomous continuation cannot invent a human action")
    choices=[] if _player_death(new) else [_entry(e) for e in added
        if e["kind"] in ("npc_resolution","scene_resolution")
        and e["actor"]!=new["player"] and e["location_id"]==after["player_location_id"]]
    if len(choices)>32:
        raise ValueError("Bounded viewer review required")
    return _seal({"scope":scope,"base":base["sha256"],"world":world,
        "viewer":new["player"],"minute":new["minute"],
        "entries":[{"entry":e,"hash":digest(e)} for e in choices]})


def approve_autonomous(candidate,*,base,world_hash,reviewed_hashes,boundary,evidence,scope):
    """Trusted director explicitly recognizes the next meaningful boundary.

    Empty visible selection is valid for a remote/time-only world advance.
    No automatic approval from a model's own prose or a journal kind.
    """
    if (scope!="synthetic" or not isinstance(candidate,dict)
        or set(candidate)!={"packet","sha256"} or not isinstance(evidence,str)
        or not evidence.strip() or len(evidence)>2000 or not isinstance(reviewed_hashes,dict)
        or boundary not in ("continue_world","player_decision","successor_choice")):
        raise ValueError("Explicit autonomous review required")
    p=candidate["packet"]
    if candidate!=stage_autonomous(p["world"],base=base,scope=scope) or world_hash!=p["world"]["sha256"]:
        raise ValueError("Changed autonomous candidate or world review")
    dead=_player_death(p["world"]["packet"]) is not None
    if (boundary=="successor_choice" and not dead) or (boundary=="player_decision" and dead):
        raise ValueError("Invalid next control boundary")
    allowed={x["entry"]["id"]:x for x in p["entries"]}
    if any(type(i) is not int or i not in allowed or allowed[i]["hash"]!=h
           for i,h in reviewed_hashes.items()):
        raise ValueError("Unsafe or changed autonomous visible entry")
    return _seal({"scope":scope,"candidate":candidate["sha256"],"world":world_hash,
        "base":p["base"],"boundary":boundary,"viewer":p["viewer"],"minute":p["minute"],
        "visible":[allowed[i]["entry"] for i in sorted(reviewed_hashes)],"evidence":evidence})


def prepare_successor(world,*,successor,scope):
    """Director-private selection receipt, not yet a playable role migration.

    No fresh world, name-only rebinding, skill or memory inheritance.
    The original terminal protagonist and actual living NPC identities
    are tied to the exact same checkpoint. Full native controller
    migration (human component, NPC roster, private memory, Talemate)
    must validate this receipt before replacing the old control session.
    """
    if scope!="synthetic" or not isinstance(successor,str) or not successor.strip():
        raise ValueError("Expected synthetic successor identity")
    packet,_=ledger(world)
    death=_player_death(packet)
    if death is None:
        raise ValueError("Current protagonist is still alive")
    npc=_native_ledger(packet)["npcs"].get(successor)
    if (successor==packet["player"] or npc is None or npc.get("name")!=successor
        or npc.get("tier") not in ("hot","warm","cold")
        or npc.get("location_id","").startswith("edward_transit_")):
        raise ValueError("Expected existing living successor at a settled location")
    physical=(packet.get("physical") or {}).get("profiles",{}).get(successor)
    return _seal({"scope":scope,"world":world["sha256"],"previous_player":packet["player"],
        "terminal_receipt":digest(death),"successor":successor,
        "successor_record":digest(npc),"successor_physical_profile":digest(physical),
        "minute":packet["minute"],"controller_migrated":False})


def autonomous_source(candidate,approval,*,base,scope):
    """Project one reviewed visible native world step into mixed source history.

    Use the original autonomous validator, not a fictional human action.
    Remote-only time passage and successor transitions need a distinct
    archive contract; refuse them here rather than invent a visible event.
    """
    if scope!="synthetic" or base is None:raise ValueError("Approved synthetic base required")
    old=validate_session(base)
    previous=old["turns"][-1]["packet"]
    if previous["action"] is None and previous["boundary"]!="continue_world":
        raise ValueError("A player decision is due before another autonomous scene")
    r=approval["packet"]
    expected=approve_autonomous(candidate,base=old["world"],world_hash=r["world"],
        reviewed_hashes={e["id"]:digest(e) for e in r["visible"]},boundary=r["boundary"],
        evidence=r["evidence"],scope=scope)
    if expected!=approval:raise ValueError("Changed autonomous approval")
    if not r["visible"] or r["boundary"]=="successor_choice":
        raise ValueError("No visible autonomous scene or successor transition")
    p={"scope":scope,"run_id":old["turns"][-1]["packet"]["run_id"],"viewer":r["viewer"],
        "minute":r["minute"],"revision":len(old["turns"])+1,"action":None,
        "consequences":copy.deepcopy(r["visible"]),"boundary":r["boundary"]}
    turn={"packet":p,"hash":digest(p)}
    checked_turn(turn)
    _match_session_world(candidate["packet"]["world"],[*old["turns"],turn],segmented=True)
    return turn


def archive_autonomous(scene,candidate,approval,*,base,scope):
    turn=autonomous_source(candidate,approval,base=base,scope=scope)
    return _archive_turn(scene,candidate["packet"]["world"],turn,base=base,scope=scope)


def stage_world_turn(world,*,base,scope,preparation=None):
    """Same publication candidate contract; null action is a typed world turn."""
    if base is None or scope!="synthetic":raise ValueError("Approved synthetic base required")
    old=validate_session(base)
    last=old["turns"][-1]["packet"]
    if last["action"] is None and last["boundary"]!="continue_world":
        raise ValueError("Player decision is due")
    raw=stage_autonomous(world,base=old["world"],scope=scope)["packet"]
    if not raw["entries"]:raise ValueError("No visible native autonomous event to publish")
    if _player_death(world["packet"]):raise ValueError("Successor transition needs specialized review")
    packet={"scope":scope,"base":base["sha256"],"revision":len(old["turns"])+1,
        "world":world,"action":None,"entries":raw["entries"]}
    if preparation is not None:
        from integrations.adventure_preparation import verify_followup
        verify_followup(base,preparation,world)
        packet["preparation"]=preparation
    return _seal(packet)
