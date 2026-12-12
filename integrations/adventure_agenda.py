"""Private bounded director agenda over existing native adapters.

No additional simulation, automatic publishing or hidden-state export to
Astra. Discover concrete eligible opportunities from a stopped checkpoint;
a trusted director recognizes the player decision boundary and selects one.
"""
from __future__ import annotations
import copy
import json
import re
from core.turns import digest
from integrations.adventure_checkpoint import restore
from integrations.adventure_talemate_checkpoint import native_journal
from integrations.adventure_talemate_scene import _entry
from integrations.adventure_turn_review import model_profile,next_local_initiative,WorldContinuationRequiresReview
from integrations.adventure_physical import deceased

def _seal(p):
    p=copy.deepcopy(p)
    return {"packet":p,"hash":digest(p)}

def _option(kind,args):
    return {"id":digest({"kind":kind,"args":args}),"kind":kind,"args":args}

def _session(base,factory):
    from scripts.native_session_rehearsal import factory as fixture_factory
    return restore(copy.deepcopy(base),factory=factory or (lambda:fixture_factory([])),scope="synthetic")


# Stable agenda lanes. Urgent native consequences stay first; other domains
# rotate using the last accepted native journal ID (not wall-clock guessing).
_URGENT_KINDS=frozenset({
    "formation_arrival","native_timed_boundary","native_road_impact_review",
})
_AGENDA_LANES=(
    frozenset({"psychology_proposal","offscreen_development","native_cast_proposal"}),
    frozenset({"native_political_initiative","native_macro_treaty_review","regional_report_response"}),
    frozenset({"native_economic_initiative"}),
    frozenset({"native_journey_arrival"}),
    frozenset({"local_initiative","remote_initiative","commander_initiative"}),
    frozenset({"regional_crisis_review"}),
    frozenset({"frontier_expansion"}),
)
_PROTECTED_KINDS=frozenset({
    "local_initiative","remote_initiative","native_political_initiative",
    "native_economic_initiative","native_journey_arrival",
})


def urgent_option(item):
    return (item["kind"] in _URGENT_KINDS or
            (item["kind"]=="native_journey_arrival" and item["args"].get("minutes",61)<=60))


def default_option(options, *, local_profile=None, visible_continuation=False):
    """Choose within the qualified provider path without losing private work.

    Local Ollama is qualified for a local initiative only. The fixture
    publication path can also stage a commander initiative. A nonurgent
    specialist item remains in the private agenda but need not block an
    available visible scene. Urgent work keeps its review boundary.
    """
    first=options[0]
    if not urgent_option(first):
        if local_profile is not None:
            return next((o for o in options if o["kind"]=="local_initiative"),first)
        if visible_continuation:
            return next((o for o in options if o["kind"] in ("local_initiative","commander_initiative")),first)
    return first


def prioritize_options(options, *, cursor, limit=31):
    """Fairly expose independent world domains without delaying due events.

    This is ordering only: it neither executes a world action nor changes
    the underlying NPC decision. A monotonically increasing accepted journal
    ID rotates domain lanes, so a busy politics/economy stream cannot always
    occupy the first agenda slot. Rejected/no-op candidates do not advance it.
    """
    if (not isinstance(options,list) or len(options)>256
        or type(cursor) is not int or cursor<0
        or type(limit) is not int or not 1<=limit<=64):
        raise ValueError("Bounded native agenda required")
    seen=set()
    groups={i:[] for i in range(len(_AGENDA_LANES))}
    urgent=[];other=[]
    for item in options:
        if (not isinstance(item,dict) or set(item)!={"id","kind","args"}
            or not isinstance(item["id"],str) or len(item["id"])!=64
            or item["id"] in seen or not isinstance(item["kind"],str)
            or not item["kind"] or not isinstance(item["args"],dict)):
            raise ValueError("Unique sealed native agenda options required")
        seen.add(item["id"])
        kind=item["kind"]
        if urgent_option(item):
            urgent.append(item)
            continue
        lane=next((i for i,kinds in enumerate(_AGENDA_LANES) if kind in kinds),None)
        if lane is None:other.append(item)
        else:groups[lane].append(item)
    ordered=list(urgent)
    start=cursor%len(_AGENDA_LANES)
    for offset in range(len(_AGENDA_LANES)):
        ordered.extend(groups[(start+offset)%len(_AGENDA_LANES)])
    ordered.extend(other)
    if len(ordered)<=limit:
        return ordered
    # Retain one available route for each autonomous/remote domain before
    # filling remaining capacity in the rotated order.
    head=ordered[:min(15,limit)]
    chosen={x["id"] for x in head}
    protected=[]
    for kind in sorted(_PROTECTED_KINDS):
        item=next((x for x in ordered if x["kind"]==kind and x["id"] not in chosen),None)
        if item is not None:
            protected.append(item);chosen.add(item["id"])
    result=head+protected
    result.extend(x for x in ordered if x["id"] not in chosen)
    return result[:limit]

def discover(base,*,boundary,scope,factory=None,local_profile=None):
    """Offer existing eligible work; never advance time or choose for player.

    Private host only. Exact state and source IDs are not transmitted to
    Astra's shared context. A due arrival is a review opportunity, not
    proof of an arrival. Personal development is a proposal opportunity.
    """
    from scripts.native_session_rehearsal import close
    if scope!="synthetic" or boundary not in ("continue_world","player_decision","successor_choice"):
        raise ValueError("Explicit synthetic director boundary required")
    p,log=native_journal(base)
    saved_profile=model_profile(p)
    if local_profile is None:
        if saved_profile!={"mode":"fixture"}:raise ValueError("Only fixture world forks are qualified by default")
    elif (factory is None or saved_profile.get("mode")!="local_ollama" or saved_profile!=local_profile):
        raise ValueError("Exact installed local model profile and factory required")
    session=_session(base,factory)
    try:
        sim,res,routes,notice,macro=session
        w=sim.ledger
        with w.lock:
            player_dead=deceased(w,w.player_name)
            if player_dead:
                status="successor_choice"
            elif boundary!="continue_world":
                status="player_decision" if boundary=="player_decision" else "boundary_mismatch"
            else:
                status="ready"
            options=[]
            if status=="ready":
                facts=w.to_dict()["world_facts"]
                from integrations.adventure_formation_travel import arrival_opportunities
                options.extend(_option("formation_arrival",{"formation":formation})
                    for formation in arrival_opportunities(session,log=log,facts=facts))
                from integrations.adventure_military import commander_opportunities
                options.extend(_option("commander_initiative",args)
                    for args in commander_opportunities(session,log=log,facts=facts))
                # Actual reviewed personal witness receipts, not an
                # inference that every witness changed personality.
                reviewed={(r["actor"],r["source_id"]) for e in log if e["kind"]=="psychology_review"
                    for r in [json.loads(e["text"])]}
                indexed={e["id"]:e for e in log}
                for e in reversed(log):
                    if e["kind"]!="salience_review":
                        continue
                    r=json.loads(e["text"])
                    actor=r["viewer"]
                    source=indexed.get(r["source_id"])
                    npc=w.get_npc(actor)
                    if (source is None or digest(_entry(source))!=r["source_hash"]
                        or e["actor"]!=actor or actor==w.player_name or npc is None
                        or deceased(w,actor) or (actor,r["source_id"]) in reviewed
                        or "edward.psychology.disposition."+digest({"actor":actor,"source":r["source_id"]}) in facts
                        or sim.roster.get_live_entity(actor) is None):
                        continue
                    options.append(_option("psychology_proposal",{"actor":actor,
                        "source_id":r["source_id"],"source_hash":r["source_hash"]}))
                    if sum(x["kind"]=="psychology_proposal" for x in options)>=4:
                        break
                # A remote actor may reconsider a belief or commitment
                # only after its own actual fired native offscreen storylet.
                from integrations.adventure_offscreen_development import opportunities as offscreen_development
                for item in offscreen_development(sim,scope=scope):
                    options.append(_option("offscreen_development",item))
                # A native actor's resolved spawn_npc request is retained
                # before its otherwise volatile casting queue is discarded.
                # It is an opportunity to generate, not an automatic person.
                from integrations.adventure_native_cast_requests import pending as pending_casts
                for item in pending_casts(w,scope=scope)[:4]:
                    options.append(_option("native_cast_proposal",{
                        "source_id":item["source_id"],"source_hash":item["source_hash"],
                        "preferred_name":item["name"]}))
                # Grounded contested control, unilateral diplomatic stances,
                # succession and agreements are individual choices in the
                # ORIGINAL WARM StoryDirector. Offering one never forces it.
                from integrations.adventure_political_initiative import opportunities as political_opportunities
                for item in political_opportunities(sim,scope=scope):
                    options.append(_option("native_political_initiative",{
                        "actor":item["actor"],"offers_hash":item["offers_hash"]}))
                # Actual local market choices: only original native
                # transfers and shipments with present stock/route capacity.
                # Independent actor may still refuse the proposed exchange.
                from integrations.adventure_economic_initiative import opportunities as economic_opportunities
                for item in economic_opportunities(sim,scope=scope):
                    options.append(_option("native_economic_initiative",{
                        "actor":item["actor"],"offers_hash":item["offers_hash"]}))
                # Real political road closures have already paused native
                # travelers and formation routes. Review their material
                # effects without inventing lost cargo or casualties.
                from integrations.adventure_political_fallout import impacts as route_impacts
                for event in route_impacts(session,scope=scope):
                    options.append(_option("native_road_impact_review",{
                        "source_id":event["source_id"],"source_hash":event["source_hash"]}))
                # The original roster owns HOT/WARM activation and the
                # native tick owns age. A local actor without an immediate
                # personally salient cue must not starve remote citizens.
                from integrations.adventure_world_initiative import opportunities as native_initiatives
                for item in native_initiatives(sim,scope=scope,limit=3):
                    options.append(_option(item["kind"],{"actor":item["actor"]}))
                # Individually delivered news may provoke a new independent
                # native decision; no local or global player broadcast.
                from integrations.adventure_regional_response import opportunities as regional_response_opportunities
                for item in regional_response_opportunities(session,scope=scope):
                    options.append(_option("regional_report_response",item))
                # The ORIGINAL Deep Time polity system independently
                # negotiates or breaches treaties and embargoes. Index
                # only its public native publication privately, never the
                # unpublished plans or an invented diplomatic resolution.
                from integrations.adventure_macro_treaties import scan_session as native_treaty_changes
                native_treaties=native_treaty_changes(session,scope=scope)
                if native_treaties is not None:
                    options.append(_option("native_macro_treaty_review",{
                        "record_hash":native_treaties["packet"]["record_hash"]}))
                # Preserve native offscreen crises as private reviewed history.
                # Reading a macro crisis does not make it known to the player.
                from integrations.adventure_regional_events import scan_session
                for event in scan_session(session,scope=scope)[:4]:
                    options.append(_option("regional_crisis_review",{
                        "event_id":event["event_id"],"status":event["status"]}))
                # The original clock may reach an already-authored local
                # or remote deadline. Only an explicit continue_world review
                # can select the time jump; no invented human wait.
                from integrations.adventure_world_clock import opportunities as clock_opportunities
                for due_event in clock_opportunities(session,scope=scope):
                    options.append(_option("native_timed_boundary",{
                        "beat":due_event["beat"],"beat_hash":due_event["beat_hash"],
                        "minutes":due_event["minutes"]}))
                # Existing cold-person journeys use original native
                # SimTimeScheduler and protected transit routes. Near-due
                # arrivals may resolve before a routine local initiative;
                # longer trips remain available for explicit host selection.
                from integrations.adventure_journey_arrivals import opportunities as journey_arrivals
                trips=journey_arrivals(session,scope=scope)
                for trip in trips:
                    option=_option("native_journey_arrival",{
                        "actor":trip["actor"],"due":trip["due"],"minutes":trip["minutes"]})
                    if trip["minutes"]<=60:
                        # A formation already due *now* is more urgent
                        # than a journey arriving later this hour.
                        after_due=sum(o["kind"]=="formation_arrival" for o in options)
                        options.insert(after_due,option)
                    else:
                        options.append(option)
                # Original native FrontierArchitect already generates a
                # location and its resident. Offer only a known adjacent
                # unexpanded stub; never invent a region or player journey.
                for stub in sorted(w.unexpanded_adjacent_locations(w.player_location_id),
                                   key=lambda x:x.location_id)[:3]:
                    options.append(_option("frontier_expansion",{"location_id":stub.location_id}))
                # Deduplicate before fair domain rotation. Due arrivals and
                # already-scheduled consequences stay first; personal, political,
                # economic, local/remote agency, regional and frontier work then
                # rotate against the last accepted native journal ID.
                options=list({x["id"]:x for x in options}.values())
                cursor=log[-1]["id"] if log else 0
                options=prioritize_options(options,cursor=cursor,limit=31)
                if not options:
                    status="no_eligible_work"
            return _seal({"scope":scope,"base":base["sha256"],"minute":p["minute"],
                "boundary":boundary,"status":status,"options":options,"private":True,
                "publication_allowed":False})
    finally:
        close(session)

def stage(base,agenda,*,choice,reviewer,scope,factory=None,local_profile=None):
    """Route exactly one offered option to the existing native adapter.

    No arbitrary arguments, model-selected imports or automatic approval.
    A subsequent candidate must pass its own established review.
    """
    from integrations.adventure_military import stage_commander_initiative
    from integrations.adventure_formation_travel import stage_arrival
    from integrations.adventure_talemate_progression import prepare
    from integrations.adventure_talemate_debut import prepare as prepare_npc_debut
    from integrations.adventure_regional_events import prepare as prepare_region,stage as stage_region
    from integrations.adventure_macro_treaties import scan_session as scan_native_treaties,stage as stage_native_treaties
    from integrations.adventure_regional_response import stage as stage_regional_response
    from integrations.adventure_frontier_casting import discover as discover_frontier, stage as stage_frontier
    from integrations.adventure_world_clock import stage as stage_timed
    from integrations.adventure_journey_arrivals import stage as stage_journey
    from integrations.adventure_political_initiative import stage as stage_politics
    from integrations.adventure_economic_initiative import stage as stage_economy
    from integrations.adventure_political_fallout import stage as stage_fallout
    from integrations.adventure_turn_review import advance_world_step,stage_autonomous
    from scripts.native_session_rehearsal import snapshot,close
    if scope!="synthetic" or not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>256:
        raise ValueError("Explicit independent synthetic review required")
    p=agenda["packet"]
    if (p["boundary"]!="continue_world" or p["status"]!="ready"
        or agenda!=discover(base,boundary=p["boundary"],scope=scope,factory=factory,local_profile=local_profile)):
        raise ValueError("Stale or changed private agenda")
    selected=[x for x in p["options"] if x["id"]==choice]
    if len(selected)!=1:
        raise ValueError("Expected one exact offered opportunity")
    item=selected[0]
    kind,args=item["kind"],item["args"]
    if local_profile is not None and kind!="local_initiative":
        raise WorldContinuationRequiresReview("specialist_review_required")
    if kind=="formation_arrival":
        result=stage_arrival(base,reviewer=reviewer,scope=scope,factory=factory,**args)
    elif kind=="commander_initiative":
        result=stage_commander_initiative(base,run_id="integration-test-agenda",
            boundary="continue_world",scope=scope,factory=factory,**args)
    elif kind in ("psychology_proposal","offscreen_development"):
        result=prepare(base,actor=args["actor"],reviewed_hashes={args["source_id"]:args["source_hash"]},
            reviewer=reviewer,scope=scope)
    elif kind=="native_cast_proposal":
        result=prepare_npc_debut(base,source_id=args["source_id"],
            source_hash=args["source_hash"],preferred_name=args["preferred_name"],
            reviewer=reviewer,scope=scope)
    elif kind=="regional_crisis_review":
        regional=prepare_region(base,scope=scope,factory=factory)
        result=stage_region(base,regional,event_id=args["event_id"],reviewer=reviewer,
            scope=scope,factory=factory)
    elif kind=="native_macro_treaty_review":
        session=_session(base,factory)
        try:
            native_offer=scan_native_treaties(session,scope=scope)
        finally:
            close(session)
        if (native_offer is None or
            native_offer["packet"]["record_hash"]!=args["record_hash"]):
            raise ValueError("Stale original national treaty publication")
        result=stage_native_treaties(base,native_offer,reviewer=reviewer,
            scope=scope,factory=factory)
    elif kind=="regional_report_response":
        result=stage_regional_response(base,recipient=args["recipient"],
            message_id=args["message_id"],report_hash=args["report_hash"],
            reviewer=reviewer,scope=scope,factory=factory)
    elif kind=="frontier_expansion":
        offer=discover_frontier(base,scope=scope,factory=factory)
        result=stage_frontier(base,offer,location_id=args["location_id"],
            reviewer=reviewer,scope=scope,factory=factory)
    elif kind=="native_timed_boundary":
        result=stage_timed(base,beat=args["beat"],beat_hash=args["beat_hash"],
            minutes=args["minutes"],reviewer=reviewer,scope=scope,factory=factory)
    elif kind=="native_journey_arrival":
        result=stage_journey(base,actor=args["actor"],due=args["due"],
            reviewer=reviewer,scope=scope,factory=factory)
    elif kind=="native_political_initiative":
        result=stage_politics(base,actor=args["actor"],offers_hash=args["offers_hash"],
            reviewer=reviewer,scope=scope,factory=factory)
    elif kind=="native_economic_initiative":
        result=stage_economy(base,actor=args["actor"],offers_hash=args["offers_hash"],
            reviewer=reviewer,scope=scope,factory=factory)
    elif kind=="native_road_impact_review":
        result=stage_fallout(base,source_id=args["source_id"],
            source_hash=args["source_hash"],reviewer=reviewer,scope=scope,factory=factory)
    elif kind in ("local_initiative","remote_initiative"):
        session=_session(base,factory)
        try:
            step=advance_world_step(session[0],actor=args["actor"],scope=scope)
            world=snapshot(session)
            if local_profile is not None:
                from integrations.adventure_checkpoint import _digest
                world["packet"]["diagnostic_model_mode"]=local_profile["mode"]
                world["packet"]["diagnostic_model_profile"]=copy.deepcopy(local_profile)
                world["sha256"]=_digest(world["packet"])
            result=stage_autonomous(world,base=base,scope=scope)
            result={"step":step,"candidate":result}
        finally:
            close(session)
    else:
        raise ValueError("Unsupported opportunity")
    return _seal({"scope":scope,"base":base["sha256"],"agenda_hash":agenda["hash"],
        "choice":choice,"kind":kind,"result":result,"status":"candidate_needs_director_review",
        "publication_allowed":False})


def stage_next(base,*,boundary,reviewer,scope,factory=None,local_profile=None,visible_continuation=False):
    """Select the first eligible item in the bounded private agenda.

    The native world controls what is actually eligible. Urgent work
    precedes the rotating private agenda. A qualified local-model path
    may select local initiative ahead of nonurgent specialist work.
    Explicit visible continuation also limits fixture selection to its
    supported visible candidate contracts.
    A trusted director can instead select another offered ID. Never loop automatically
    past a meaningful player boundary, and never approve one's own result.
    """
    agenda=discover(base,boundary=boundary,scope=scope,factory=factory,local_profile=local_profile)
    p=agenda["packet"]
    if p["status"]!="ready":
        return _seal({"scope":scope,"base":base["sha256"],"status":p["status"],
            "agenda_hash":agenda["hash"],"publication_allowed":False})
    choice=default_option(p["options"],local_profile=local_profile,
        visible_continuation=visible_continuation)
    return stage(base,agenda,choice=choice["id"],reviewer=reviewer,
        scope=scope,factory=factory,local_profile=local_profile)

def stage_no_development(base,agenda,*,choice,reason,reviewer,scope,factory=None):
    """Record an independently reviewed no-change on one exact witness.

    This is not a permanent ban on development. New personally experienced
    consequences create new opportunities. No invented mood, relationship,
    player intent or physical change is written.
    """
    from scripts.native_session_rehearsal import snapshot,close
    if (scope!="synthetic" or not isinstance(reason,str) or not reason.strip()
        or len(reason)>1000 or not isinstance(reviewer,str) or not reviewer.strip()
        or len(reviewer)>256):
        raise ValueError("Explicit independent no-change review required")
    if agenda!=discover(base,boundary="continue_world",scope=scope,factory=factory):
        raise ValueError("Stale or changed private agenda")
    matches=[o for o in agenda["packet"]["options"] if o["id"]==choice
        and o["kind"] in ("psychology_proposal","offscreen_development")]
    if len(matches)!=1:
        raise ValueError("Expected one exact personal development opportunity")
    args=matches[0]["args"]
    session=_session(base,factory)
    try:
        w=session[0].ledger
        with w.lock:
            key="edward.psychology.disposition."+digest({"actor":args["actor"],"source":args["source_id"]})
            if key in w.to_dict()["world_facts"]:
                raise ValueError("Personal opportunity already reviewed")
            receipt={**args,"minute":w.clock_minutes,"status":"no_durable_change",
                "reason":reason,"reviewer":reviewer}
            w.set_world_fact(key,digest(receipt))
            w.append_narrative_entry(kind="psychology_disposition",actor=args["actor"],
                text=json.dumps(receipt,sort_keys=True,ensure_ascii=False),
                location_id=w.get_npc(args["actor"]).location_id)
        return _seal({"scope":scope,"base":base["sha256"],"world":snapshot(session),
            "receipt":receipt,"status":"candidate_needs_director_review","publication_allowed":False})
    finally:
        close(session)


def run_reviewed_sequence(base,*,boundary,reviewer,review,limit,scope,factory=None,max_minutes=60,select=None):
    """Bounded private multi-step chain; caller owns independent review.

    The callback receives exact private candidate and current checkpoint
    copies, not public/shared provider input. It returns an explicitly
    bound decision; no arbitrary world replacement is accepted. A rejected
    step never advances the accepted checkpoint. A psychological proposal
    pauses for the existing detached Talemate process unless the reviewer
    explicitly confirms that no durable development occurred. No publication
    or paired narrative archive is performed by this function.
    """
    from integrations.adventure_turn_review import approve_autonomous,_native_ledger
    from integrations.adventure_talemate_checkpoint import match_journal_extension
    if (scope!="synthetic" or boundary not in ("continue_world","player_decision","successor_choice")
        or type(limit) is not int or not 1<=limit<=8 or not callable(review)
        or (select is not None and not callable(select))
        or type(max_minutes) is not int or not 1<=max_minutes<=1440
        or not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>256):
        raise ValueError("Bounded independently reviewed synthetic sequence required")
    current=copy.deepcopy(base)
    steps=[]
    visible=[]
    status="budget_exhausted"
    pending=None
    for _ in range(limit):
        agenda=discover(current,boundary=boundary,scope=scope,factory=factory)
        p=agenda["packet"]
        if p["status"]!="ready":
            status=p["status"]
            if status in ("player_decision","successor_choice"):
                boundary=status
            break
        # A specialist caller may select an exact offered ID instead of
        # relying on whatever domain the default rotation currently favors.
        if select is None:
            choice=p["options"][0]
        else:
            ident=select(copy.deepcopy(p["options"]))
            matches=[o for o in p["options"] if o["id"]==ident]
            if len(matches)!=1:raise ValueError("Selector must choose one offered native opportunity")
            choice=matches[0]
        candidate=stage(current,agenda,choice=choice["id"],reviewer=reviewer,
            scope=scope,factory=factory)
        # A separate host review, never a self-approval inferred from the
        # model response or simply because stage() returned successfully.
        decision=review(copy.deepcopy(current),copy.deepcopy(candidate))
        if (not isinstance(decision,dict)
            or set(decision)!={"candidate_hash","decision","boundary","evidence","visible"}
            or decision["candidate_hash"]!=candidate["hash"]
            or decision["decision"] not in ("accept","reject","defer","no_development")
            or decision["boundary"] not in ("continue_world","player_decision","successor_choice")
            or not isinstance(decision["evidence"],str) or not decision["evidence"].strip()
            or len(decision["evidence"])>1000 or not isinstance(decision["visible"],dict)):
            raise ValueError("Exact independent candidate review required")
        d=decision["decision"]
        if d in ("reject","defer"):
            if decision["visible"]:
                raise ValueError("Rejected or deferred candidate has no approved observations")
            status="review_rejected" if d=="reject" else "review_deferred"
            pending=candidate
            break
        kind=choice["kind"]
        payload=candidate["packet"]["result"]
        approval=None
        approval_record=None
        if kind=="native_cast_proposal":
            if decision["visible"]:
                raise ValueError("New NPC generator briefs are private")
            status="npc_generation_pending"
            pending=candidate
            break
        if kind in ("psychology_proposal","offscreen_development"):
            if d!="no_development":
                if decision["visible"]:
                    raise ValueError("Psychology proposals are private")
                status=("offscreen_development_pending"
                        if kind=="offscreen_development" else "psychology_proposal_pending")
                pending=candidate
                break
            if decision["visible"]:
                raise ValueError("Private no-development review cannot publish observations")
            resolved=stage_no_development(current,agenda,choice=choice["id"],
                reason=decision["evidence"],reviewer=reviewer,scope=scope,factory=factory)
            world=resolved["packet"]["world"]
            approval=resolved["hash"]
            approval_record=resolved
        elif d!="accept":
            raise ValueError("No-development decision requires a personal opportunity")
        elif kind in ("formation_arrival","regional_crisis_review",
                       "native_macro_treaty_review","frontier_expansion",
                       "native_road_impact_review"):
            if decision["visible"]:
                raise ValueError("Private offscreen review cannot assert player observations")
            world=payload["packet"]["world"]
            approval=payload["hash"]
            approval_record=payload
        else:
            if kind in ("remote_initiative","native_timed_boundary",
                        "native_journey_arrival","native_political_initiative",
                        "native_economic_initiative") and decision["visible"]:
                raise ValueError("Remote NPC events do not directly become player knowledge")
            auto=(payload["packet"]["candidate"]
                  if kind in ("commander_initiative","regional_report_response",
                              "native_timed_boundary","native_journey_arrival",
                              "native_political_initiative","native_economic_initiative")
                  else payload["candidate"])
            world=auto["packet"]["world"]
            approved=approve_autonomous(auto,base=current,world_hash=world["sha256"],
                reviewed_hashes=decision["visible"],boundary=decision["boundary"],
                evidence=decision["evidence"],scope=scope)
            approval=approved["sha256"]
            approval_record=approved
            visible.extend(approved["packet"]["visible"])
        old,old_log=native_journal(current)
        new,new_log=native_journal(world)
        before,after=_native_ledger(old),_native_ledger(new)
        if (world["sha256"]==current["sha256"] or new["minute"]<old["minute"]
            or new["player"]!=old["player"] or model_profile(new)!=model_profile(old)
            or any(before[k]!=after[k] for k in ("player_location_id","player_inventory","player_status"))):
            raise ValueError("Sequence changed protected player state or did not progress")
        added=match_journal_extension(old_log,new_log) if old_log else new_log
        if any(e["kind"]=="player_action" for e in added):
            raise ValueError("Sequence cannot invent a human action")
        if new["minute"]-base["packet"]["minute"]>max_minutes:
            status="time_budget_exhausted"
            pending=candidate
            # The speculative step was not accepted into the chain.
            if kind in ("commander_initiative","local_initiative",
                        "remote_initiative","regional_report_response",
                        "native_timed_boundary","native_journey_arrival",
                        "native_political_initiative","native_economic_initiative"):
                count=len(approved["packet"]["visible"])
                if count:
                    del visible[-count:]
            break
        dead=any(x["actor"]==new["player"] for x in (new.get("physical") or {}).get("deaths",[]))
        boundary=decision["boundary"]
        if dead:
            boundary="successor_choice"
        elif boundary=="successor_choice":
            raise ValueError("Living player cannot require successor selection")
        steps.append({"kind":kind,"choice":choice["id"],"base":current["sha256"],
            "candidate":candidate["hash"],"approval":approval,"review":copy.deepcopy(decision),
            "world":world["sha256"],"approval_record":approval_record})
        current=copy.deepcopy(world)
        if boundary!="continue_world":
            status=boundary
            break
    return _seal({"scope":scope,"base":base["sha256"],"world":current,
        "steps":steps,"visible":visible,"pending":pending,"status":status,
        "max_minutes":max_minutes,
        "boundary":boundary,"publication_allowed":False})
