"""Actual local native Adventure rehearsal from the combined migration plan.

Diagnostic ONLY: no macro-world invented for a missing polity mapping,
no canonical activation or archive replacement. Explicit Astra director opt-in only.
The old source and unresolved actors remain private and immutable.
"""
from __future__ import annotations
from core.turns import digest
from integrations.canon_migration_mapping import _seal
from integrations.canon_migration_plan import prepare_plan,native_traits
from integrations.adventure_migration_assembly import assemble

def review_resume(plan,*,observation,inventory,status,evidence,reviewer,scope,inventory_complete=True):
    if (scope!="synthetic" or type(inventory_complete) is not bool or digest(plan["packet"])!=plan["hash"]
        or plan["packet"]["status"]!="private_integrated_rehearsal_plan"
        or not isinstance(inventory,list) or len(inventory)>256
        or any(not isinstance(v,str) or not v.strip() or v!=v.strip() or len(v)>256 for v in inventory)
        or any(not isinstance(v,str) or not v.strip() or len(v)>limit
               for v,limit in ((observation,12000),(status,2000),(evidence,2000),(reviewer,500)))):
        raise ValueError("Exact explicit reviewed local resume data required")
    packet={"scope":scope,"plan":plan["hash"],"boundary":plan["packet"]["boundary"],
        "observation":observation,"inventory":inventory,"player_status":status,
        "reviewer":reviewer,"evidence":evidence,"status":"private_resume_review",
        "canonical_activation_allowed":False}
    if not inventory_complete:packet["inventory_complete"]=False
    return _seal(packet)

def open_rehearsal(capture,identities,geography,routes,physical,plan,resume,*,input_reader,model,scope,
                   macro_attachment=None,encounter=None,notion_profiles=None,astra_director=None,notion_memory=None):
    """Build original human/GM/NPC agents using only reviewed local seed data.

    The caller supplies a trusted offline fixture or explicitly selects the shared Astra director. A zero relative
    clock is diagnostic, not a calendar date. No autonomous advance during
    construction. The returned local session has no invented macro layer.
    """
    from examples.adventure import story_state,runner
    from concordia.components.agent.human_act_component import HumanActComponent
    from integrations.adventure_emotions import make_emotional_adventure
    from integrations.adventure_resources import ResourceBinding
    from integrations.adventure_routes import RouteBinding,Route
    from integrations.adventure_physical import PhysicalBinding
    from examples.adventure.roster_manager import extract_entity_memories
    if scope!="synthetic" or not callable(input_reader):
        raise ValueError("Explicit stopped local rehearsal and human reader required")
    director_profile=None
    if astra_director is None:
        if not isinstance(model,runner.RichLocalMockModel):
            raise ValueError("Explicit offline fixture or Astra director required")
    else:
        if (model is not None or not isinstance(astra_director,dict)
            or set(astra_director)!={"bridge","request","allow_shared_director"}
            or astra_director["allow_shared_director"] is not True
            or encounter is None or notion_profiles is None or notion_memory is None):
            raise ValueError("Astra-only restored rehearsal requires explicit director, Notion profiles and encounter")
        from local_web import canon_memory
        canon_memory.validate(notion_memory)
        if notion_profiles["packet"]["notion_snapshot"]!=notion_memory["hash"]:
            raise ValueError("Astra director requires the matching automatic Notion cache")
        from providers.astra.native_model import profile,make_model
        director_profile=profile(astra_director["bridge"])|{"scope":"story-director","notion_snapshot":notion_memory["hash"]}
        model=make_model(astra_director["bridge"],astra_director["request"],scope="story-director",allow_shared_director=True)
    p=plan["packet"]
    if plan!=prepare_plan(capture,identities,geography,routes,physical,
            placements=p["placements"],reviewer=p["reviewer"],notion_profiles=notion_profiles,player_physical=p.get("player_physical")):
        raise ValueError("Exact integrated plan required")
    q=resume["packet"]
    if resume!=review_resume(plan,observation=q["observation"],inventory=q["inventory"],
            status=q["player_status"],evidence=q["evidence"],reviewer=q["reviewer"],scope=scope,
            inventory_complete=q.get("inventory_complete",True)):
        raise ValueError("Changed resume review")
    if not p["seeds"] or not any(a["location"]==p["player_location"] for a in p["seeds"]):
        raise ValueError("Diagnostic requires at least one reviewed local NPC")
    # Reuse the qualified structural assembly rather than reconstructing
    # profiles, conditions or map semantics in a second simulator.
    detached,old_guard,old_resources=assemble(capture,identities,geography,routes,physical,plan,scope=scope,notion_profiles=notion_profiles)
    try:
        topology=detached.to_dict()["locations"]
        stock=old_resources.snapshot()
        physical_state=old_guard.physical.snapshot() if old_guard.physical else None
        edges=old_guard.snapshot_routes()
    finally:
        old_guard.close()
        old_resources.close()
        detached.bus.close()
    seeds=[story_state.SeedNpc(name=a["native_name"],role_summary=a["role_summary"],
        goal=a["goal"],traits=native_traits(a),location_name=a["location"],
        tier="hot" if a["location"]==p["player_location"] else "cold",
        formative_memories=a["memories"],relationships=a["relationships"]) for a in p["seeds"]]
    bible=story_state.WorldBible(title="NONCANONICAL: reviewed local migration rehearsal",
        premise="Private synthetic local migration rehearsal. Do not infer missing world facts.",
        starting_location=story_state.StartingLocation(name=p["player_location"],exits={}),
        starting_inventory=q["inventory"],seed_npcs=seeds)
    sim=make_emotional_adventure(model=model,player_act_component=HumanActComponent(input_reader=input_reader),
        bible=bible,scope=scope,physical_context=True,player_name=p["player"],
        max_hot_npcs=max(1,len(seeds)),max_warm_npcs=1,
        reviewed_resume_observation=q["observation"],reviewed_resume_status=q["player_status"],
        batched_emotions=astra_director is not None,combined_npc_action=astra_director is not None)
    resources=guard=None
    try:
        w=sim.ledger
        # The upstream constructor can synthesize shortcuts when it is
        # given multiple starting exits. Supply none; install only the
        # exact reviewed directed topology after seeding registered rooms.
        for slug in topology:
            if w.ensure_stub_location(slug)!=slug:
                raise ValueError("Native location alias collision")
        for slug,node in topology.items():
            w.expand_location(slug,name=node["name"],description=node["description"],exits=node["exits"])
        resources=ResourceBinding.restore(w,stock|{"world":w.to_dict()},scope=scope,restore_world=False)
        guard=RouteBinding(w,[Route(**r) for r in edges],scope=scope)
        if physical_state is not None:
            PhysicalBinding.restore(guard,resources,physical_state,scope=scope)
            guard.physical.attach_terminal_player(sim)
        actual=w.to_dict()
        if (set(actual["locations"])!=set(topology)
            or set(actual["npcs"])!={s.name for s in seeds}
            or actual["player_name"]!=p["player"] or actual["player_location_id"]!=p["player_location"]
            or actual["player_inventory"]!=q["inventory"] or actual["player_status"]!=q["player_status"]
            or w.clock_minutes!=0 or actual["narrative_log"] or sim.player_steps_completed!=0):
            raise ValueError("Unexpected default or activity at reviewed resume")
        for slug,node in topology.items():
            placed=w.get_location(slug)
            if placed.name!=node["name"] or placed.exits!=node["exits"]:
                raise ValueError("Native topology differs at reviewed resume")
        for a in p["seeds"]:
            rec=w.get_npc(a["native_name"])
            if (rec.location_id!=a["location"] or rec.formative_memories!=a["memories"]
                or rec.traits!=native_traits(a)):
                raise ValueError("Native actor projection differs")
            if a["location"]==p["player_location"]:
                live=sim.roster.get_live_entity(a["native_name"])
                if live is None or any(m not in extract_entity_memories(live) for m in a["memories"]):
                    raise ValueError("Native personal memory not installed")
        queued=sim.observation_queue.get_all()
        if queued.get(p["player"],[])!=[q["observation"]]:
            raise ValueError("Unexpected player opening observation")
        sim._edward_migration_origin=(plan["hash"],resume["hash"])
        sim._edward_migration_director_profile=director_profile
        sim._edward_inventory_complete=q.get("inventory_complete",True)
        if encounter is not None:
            from integrations.canon_migration_perception import verify_bound_encounter
            from integrations.adventure_reviewed_observations import ReviewedObservations
            if set(encounter)!={"source","binding"} or any(v for k,v in queued.items() if k!=p["player"]):
                raise ValueError("Unexpected unreviewed initial observations")
            policy=verify_bound_encounter(capture,identities,plan,encounter["source"],encounter["binding"],scope=scope)
            sim._edward_reviewed_observations=ReviewedObservations(sim,policy,scope=scope)
            sim._edward_encounter_origin=encounter["binding"]["hash"]
            if astra_director is not None:
                _bind_astra_context(sim,model,plan,policy,notion_profiles,notion_memory)
        if macro_attachment is not None:
            from integrations.canon_migration_economy import attachment_options
            from integrations.adventure_macro import MacroBinding
            options=attachment_options(capture,geography,plan,macro_attachment)
            sim._edward_migration_macro=MacroBinding(w,scope=scope,**options)
            sim._edward_migration_macro_origin=macro_attachment["hash"]
        return sim,resources,guard
    except Exception:
        inbox=getattr(sim,"_edward_reviewed_observations",None)
        if inbox is not None: inbox.close()
        if guard is not None: guard.close()
        if resources is not None: resources.close()
        sim.stop()
        raise

def close_rehearsal(session):
    sim,resources,guard=session
    macro=getattr(sim,"_edward_migration_macro",None)
    if macro is not None:
        macro.close()
    inbox=getattr(sim,"_edward_reviewed_observations",None)
    if inbox is not None:
        inbox.close()
    guard.close()
    resources.close()
    sim.stop()


def snapshot_local(session,*,scope):
    """Private stopped local snapshot; explicitly not the full-world schema."""
    from integrations.adventure_checkpoint import _digest,_json
    from examples.adventure.world_ledger import DEFAULT_WORLD_LEDGER_COMPONENT_KEY
    sim,resources,guard=session
    w=sim.ledger
    if (scope!="synthetic" or sim.is_turn_busy() or resources.world is not w or guard.world is not w
        or guard._closed or guard._active is not None or guard._player_permit is not None
        or guard.last_rejection is not None or guard.journeys is not None
        or (guard.physical is not None and
            (guard.physical._permit is not None or guard.physical._response_permit is not None))):
        raise ValueError("Expected reviewed stopped local boundary")
    plan,resume=sim._edward_migration_origin
    with w.lock:
        native=sim.make_checkpoint_data()
        saved=native["game_masters"][sim.game_master.name]["components"]["context_components"][DEFAULT_WORLD_LEDGER_COMPONENT_KEY]
        res=resources.snapshot()
        if _json(res.pop("world"))!=_json(saved):
            raise ValueError("Native local world differs from resource snapshot")
        payload={"schema":1,"scope":scope,"status":"private_local_rehearsal",
            "plan":plan,"resume":resume,"minute":w.clock_minutes,"player":w.player_name,
            "native_adventure":native,"resources":res,"routes":guard.snapshot_routes(),
            "physical":guard.physical.snapshot() if guard.physical else None,
            "canonical_activation_allowed":False}
        threads=getattr(sim,"_edward_director_threads",[])
        if threads:payload["director_threads"]=threads
        if not getattr(sim,"_edward_inventory_complete",True):payload["inventory_complete"]=False
        if getattr(sim,"_edward_migration_director_profile",None) is not None:
            payload["astra_director_profile"]=sim._edward_migration_director_profile
        macro=getattr(sim,"_edward_migration_macro",None)
        if macro is not None:
            # Snapshot never advances politics/economy implicitly. The
            # trusted director must explicitly synchronize first.
            payload["macro"]=macro.snapshot()
            payload["macro_attachment"]=sim._edward_migration_macro_origin
        inbox=getattr(sim,"_edward_reviewed_observations",None)
        if inbox is not None:
            from concordia.components.game_master.make_observation import DEFAULT_MAKE_OBSERVATION_COMPONENT_KEY
            approved=native["game_masters"][sim.game_master.name]["components"]["context_components"][DEFAULT_MAKE_OBSERVATION_COMPONENT_KEY]["queue"]
            if _json(approved)!=_json(inbox.validate_approved_queue()):
                raise ValueError("Approved native observation queue changed during snapshot")
            revealed=getattr(sim,"_edward_revealed_names",[])
            if revealed:payload["revealed_names"]=list(revealed)
            generated=getattr(sim,"_edward_generated_cast",[])
            if generated:payload["generated_cast"]=generated
            payload["encounter"]=sim._edward_encounter_origin
            payload["observation_quarantine"]=inbox.snapshot()
        import json
        payload=json.loads(_json(payload))
        return {"packet":payload,"hash":_digest(payload)}

def restore_local(checkpoint,capture,identities,geography,routes,physical,plan,resume,*,input_reader,model,scope,
                  macro_attachment=None,encounter=None,notion_profiles=None,astra_director=None,notion_memory=None):
    """Fresh local native restore; no macro-world invented for missing data."""
    from integrations.adventure_checkpoint import _digest,_json,verify_native_roster
    from integrations.adventure_resources import ResourceBinding
    from integrations.adventure_routes import RouteBinding,Route
    from integrations.adventure_physical import PhysicalBinding
    from examples.adventure.world_ledger import DEFAULT_WORLD_LEDGER_COMPONENT_KEY
    from concordia.components.agent.memory import DEFAULT_MEMORY_COMPONENT_KEY
    if (scope!="synthetic" or set(checkpoint)!={"packet","hash"}
        or _digest(checkpoint["packet"])!=checkpoint["hash"]):
        raise ValueError("Exact private local snapshot required")
    p=checkpoint["packet"]
    if (p["schema"]!=1 or p["scope"]!=scope or p["status"]!="private_local_rehearsal"
        or p["canonical_activation_allowed"] is not False or p["plan"]!=plan["hash"]
        or p["resume"]!=resume["hash"] or p["player"]!=plan["packet"]["player"]
        or type(p["minute"]) is not int or p["minute"]<0):
        raise ValueError("Local snapshot belongs to another reviewed origin")
    if p.get("inventory_complete",True)!=resume["packet"].get("inventory_complete",True):
        raise ValueError("Saved inventory knowledge differs")
    if ("astra_director_profile" in p)!=(astra_director is not None):
        raise ValueError("Restore requires the original director mode")
    if astra_director is not None:
        from providers.astra.native_model import profile
        if notion_memory is None or p["astra_director_profile"]!=(profile(astra_director["bridge"])|{"scope":"story-director","notion_snapshot":notion_memory["hash"]}):
            raise ValueError("Saved Astra director bridge differs")
    macro_options=None
    if ("macro" in p)!=("macro_attachment" in p) or ("macro" in p)!=(macro_attachment is not None):
        raise ValueError("Exact reviewed diagnostic macro attachment required on restore")
    if macro_attachment is not None:
        from integrations.canon_migration_economy import attachment_options
        macro_options=attachment_options(capture,geography,plan,macro_attachment)
        if (p["macro_attachment"]!=macro_attachment["hash"] or p["macro"]["epoch"]!=0
            or any(p["macro"].get(k)!=v for k,v in macro_options.items())):
            raise ValueError("Saved macro configuration differs from reviewed attachment")
    if ("encounter" in p)!=("observation_quarantine" in p) or ("encounter" in p)!=(encounter is not None):
        raise ValueError("Exact reviewed encounter required on restore")
    if encounter is not None and p["encounter"]!=encounter["binding"]["hash"]:
        raise ValueError("Saved encounter differs from reviewed source")
    sim,res,guard=open_rehearsal(capture,identities,geography,routes,physical,plan,resume,
        input_reader=input_reader,model=model,scope=scope,encounter=encounter,notion_profiles=notion_profiles,astra_director=astra_director,notion_memory=notion_memory)
    attached=[]
    try:
        guard.close()
        res.close()
        native=p["native_adventure"]
        saved=native["game_masters"][sim.game_master.name]["components"]["context_components"][DEFAULT_WORLD_LEDGER_COMPONENT_KEY]
        if saved["player_name"]!=p["player"] or saved["clock_minutes"]!=p["minute"]:
            raise ValueError("Saved local identity or time differs")
        for policy in ("knowledge_policy","movement_policy","journey_policy"):
            if saved.get(policy)!=sim.ledger.to_dict().get(policy):
                raise ValueError("Incompatible native "+policy)
        generated=p.get("generated_cast",[])
        if generated:
            if astra_director is None or encounter is None:raise ValueError("Generated local cast requires Astra")
            from integrations.adventure_local_cast import validate_cast_extension,cast_policy
            from examples.adventure.world_ledger import NpcRecord,NpcTier
            validate_cast_extension(generated,generated,saved,encounter["binding"]["packet"])
            sim._edward_generated_cast=generated
            for row in generated:
                rec=NpcRecord.from_dict(saved["npcs"][row["profile"]["name"]])
                sim.roster.spawn_npc(rec,initial_tier=NpcTier.HOT,rebalance=False)
        sim.load_from_checkpoint(native)
        from integrations.adventure_local_threads import validate_state
        sim._edward_director_threads=validate_state(p.get("director_threads",[]))
        # Native NPC council state also writes to the shared ledger during
        # restore. The WorldLedger owns the saved personal decision state.
        _restore_saved_councils(sim.ledger,saved["npcs"])
        verify_native_roster(sim,native)
        w=sim.ledger
        actual=w.to_dict()
        for key in ("player_name","clock_minutes","player_location_id","player_inventory","player_status",
                    "locations","npcs","world_facts","narrative_log","story"):
            if _json(actual[key])!=_json(saved[key]):
                raise ValueError("Local native restore changed "+_first_difference(saved[key],actual[key],key))
        wanted=native["entities"][p["player"]]["components"]["context_components"][DEFAULT_MEMORY_COMPONENT_KEY]
        if _json(sim.player_entity.get_component(DEFAULT_MEMORY_COMPONENT_KEY).get_state())!=_json(wanted):
            raise ValueError("Local native human memory differs")
        resources=ResourceBinding.restore(w,p["resources"]|{"world":saved},scope=scope,restore_world=False)
        attached.append(resources)
        routes_binding=RouteBinding(w,[Route(**r) for r in p["routes"]],scope=scope)
        attached.append(routes_binding)
        if p["physical"] is not None:
            PhysicalBinding.restore(routes_binding,resources,p["physical"],scope=scope)
            routes_binding.physical.attach_terminal_player(sim)
        if macro_options is not None:
            from integrations.adventure_macro import MacroBinding,compare_saved_macro
            macro=MacroBinding.restore(w,p["macro"],scope=scope)
            attached.append(macro)
            if compare_saved_macro(p["macro"],macro.snapshot()):
                raise ValueError("Diagnostic macro restore differs from saved state")
            sim._edward_migration_macro=macro
            sim._edward_migration_macro_origin=macro_attachment["hash"]
        if encounter is not None:
            from concordia.components.game_master.make_observation import DEFAULT_MAKE_OBSERVATION_COMPONENT_KEY
            inbox=sim._edward_reviewed_observations
            from integrations.adventure_local_cast import cast_policy
            sim._edward_revealed_names=p.get("revealed_names",[])
            inbox.policy=cast_policy(encounter["binding"]["packet"],generated,sim._edward_revealed_names)
            for row in generated:
                name=row["profile"]["name"]
                inbox._names.add(name)
                inbox._locations[name]=saved["npcs"][name]["location_id"]
            approved=native["game_masters"][sim.game_master.name]["components"]["context_components"][DEFAULT_MAKE_OBSERVATION_COMPONENT_KEY]["queue"]
            if _json(approved)!=_json(inbox.validate_approved_queue()):
                raise ValueError("Approved native observation queue differs after restore")
            inbox.restore(p["observation_quarantine"])
        return sim,resources,routes_binding
    except Exception:
        inbox=getattr(sim,"_edward_reviewed_observations",None)
        if inbox is not None: inbox.close()
        for b in reversed(attached):
            b.close()
        sim.stop()
        raise


def _first_difference(expected,actual,path):
    """Report only the first differing field, without leaking private text."""
    if type(expected)!=type(actual):
        return path+".type"
    if isinstance(expected,dict):
        if set(expected)!=set(actual):
            return path+".keys"
        for k in sorted(expected):
            if expected[k]!=actual[k]:
                return _first_difference(expected[k],actual[k],path+"."+k)
    elif isinstance(expected,list):
        if len(expected)!=len(actual):
            return path+".length"
        for n,(a,b) in enumerate(zip(expected,actual)):
            if a!=b:
                return _first_difference(a,b,path+"["+str(n)+"]")
    return path


def _restore_saved_councils(world,saved_npcs):
    """Reconcile the duplicated native council state from the ledger.

    Preserve the saved winner, voice definitions and options, not a fresh
    vote. Other NPC fields are still compared verbatim by restore_local.
    """
    from examples.adventure.world_ledger import NpcRecord
    from integrations.adventure_checkpoint import _json
    for name,row in saved_npcs.items():
        rec=NpcRecord.from_dict(row)
        keys=("sub_minds","active_voice_options","last_winning_voice")
        restored=rec.to_dict()
        if any(_json(restored[k])!=_json(row[k]) for k in keys):
            raise ValueError("Native council serialization differs from saved ledger")
        world.update_npc_sub_minds(name,sub_minds=rec.sub_minds,
            active_voice_options=rec.active_voice_options,last_winning_voice=rec.last_winning_voice)


def sync_local_macro(session,*,scope):
    """Advance the original macro engine only at a stopped local boundary."""
    sim,resources,guard=session
    macro=getattr(sim,"_edward_migration_macro",None)
    if (scope!="synthetic" or macro is None or sim.is_turn_busy() or guard._closed
        or guard._active is not None or guard._player_permit is not None
        or guard.last_rejection is not None or macro.world is not sim.ledger):
        raise ValueError("Expected reviewed stopped local macro boundary")
    return macro.sync()


def _bind_astra_context(sim,model,plan,policy,profiles,memory):
    """Director-only factual context from the exact migrated Notion cards.

    No raw archive, credentials, or DB connection. Actual NPC decision
    components retain their own memory; the GM receives the reviewed
    local communication channels, canonical nature and physical scale.
    This is narrative separation, not a proof of provider isolation.
    """
    from scripts.native_turn import foreground_context
    p=plan["packet"]
    cards={r["actor"]:r for r in profiles["packet"]["profiles"]}
    seeds={r["actor"]:r for r in p["seeds"]}
    actors=policy["review"]["packet"]["actors"]
    facts=[]
    for a in actors:
        if a["actor"] not in seeds:continue
        row=cards[a["actor"]]
        prop=row["source_page"]["properties"]
        fields={k:prop[k] for k in ("Раса / природа","Рост","Внешность","Речевые якоря") if prop.get(k)}
        facts.append({"name":a["native_name"],"public_label":a["public_label"],
            "name_known":a["name_known"],"access":a["access"],
            "comprehension":a["comprehension"],"speech_mode":a["speech_mode"],
            "translation_sources":[b["native_name"] for b in actors if b["actor"] in a["translation_sources"]],
            "source":row["notion_page_id"],"version":row["notion_source_version"],"facts":fields})
    # The current scene body is already in the automatic Notion cache.
    # Keep whole recent blocks, never scrape the entire archive on each call.
    scene=memory["packet"]["story"]["packet"]["current_scene"]
    if scene["properties"].get("Конечная секунда")!=p["boundary"]["endpoint"]:
        raise ValueError("Director scene differs from the recovered boundary")
    def texts(blocks):
        for b in blocks:
            if b["text"].strip():yield b["text"]
            yield from texts(b.get("children",[]))
    recent=[];remaining=3600
    for t in reversed(list(texts(scene["blocks"]))):
        if len(t)>remaining:break
        recent.append(t);remaining-=len(t)+1
    recent.reverse()
    def context(actor):
        result=foreground_context(sim,actor=actor)
        result["inventory_complete"]=sim._edward_inventory_complete
        # Retrieved scene history belongs to the director, not the NPC's
        # private acting prompt. Keep source identity and original excerpt.
        from integrations.adventure_local_threads import director_context
        result["director_threads"]=director_context(sim.ledger,getattr(sim,"_edward_director_threads",[]))
        result["director_historical_evidence"]=getattr(sim,"_edward_director_history",[])
        result["director_source_rules"]=getattr(sim,"_edward_director_rules",[])
        if not sim._edward_inventory_complete and "player_inventory" in result:
            result["confirmed_inventory_items"]=result.pop("player_inventory")
        live_labels={a["native_name"]:a for a in sim._edward_reviewed_observations.policy["review"]["packet"]["actors"]}
        local_facts=[f|{"public_label":live_labels[f["name"]]["public_label"],"name_known":live_labels[f["name"]]["name_known"]} for f in facts]
        local_facts.extend({"name":a["native_name"],"public_label":a["public_label"],"name_known":a["name_known"],
            "access":a["access"],"comprehension":a["comprehension"],"speech_mode":a["speech_mode"],"translation_sources":[],
            "facts":{"origin":"Generated in this local story, not source canon"}} for a in live_labels.values() if a["actor"].startswith("generated-"))
        result["recovered_scene"]={"source_scene":p["boundary"]["source_scene"],
            "endpoint":p["boundary"]["endpoint"],"local_perception":local_facts,
            "prior_scene_excerpt":recent,"excerpt_is_historical":True}
        return result
    model.bind_foreground_context(context)
    sim._edward_director_model=model


def advance_local_player(session,action,*,scope):
    """One exact human decision through the pinned native resolver.

    The reviewed observation queue deliberately blocks whole-engine play.
    Use the original human component, native observation and resolver, as
    advance_world_step does for NPCs. Do not clear the quarantine or invent
    a second player decision. The caller owns a disposable candidate.
    """
    import time
    from concordia.typing import entity
    from concordia.components.game_master import make_observation
    sim,resources,guard=session
    inbox=getattr(sim,"_edward_reviewed_observations",None)
    if (scope!="synthetic" or inbox is None or sim.is_turn_busy()
        or not isinstance(action,str) or not action.strip() or len(action)>16000
        or guard._closed or guard.last_rejection is not None
        or guard._active is not None or guard._player_permit is not None):
        raise ValueError("Expected one explicit stopped local human decision")
    inbox.require_reviewed_boundary()
    action=action.strip()
    w=sim.ledger
    before=sim.player_steps_completed
    log=w.get_narrative_log()
    last=log[-1]["id"] if log else 0
    from integrations.adventure_physical import deceased
    if deceased(w,w.player_name):
        raise ValueError("Deceased player cannot take a voluntary turn")
    comp=sim.game_master.get_component(make_observation.DEFAULT_MAKE_OBSERVATION_COMPONENT_KEY)
    spec=entity.ActionSpec(call_to_action=make_observation.DEFAULT_CALL_TO_MAKE_OBSERVATION.format(name=w.player_name),
        output_type=entity.OutputType.MAKE_OBSERVATION,tag="diagnostic")
    observation=comp.pre_act(spec)
    if observation:sim.player_entity.observe(observation)
    selected=sim.player_entity.act(entity.free_action_spec(
        call_to_action="Enter the player's next voluntary decision.",tag="diagnostic"))
    if selected.strip()!=action:
        raise ValueError("Native human action differs from submitted choice")
    sim.scene_resolver._resolve_foreground_turn(w.player_name,action,time.perf_counter())
    added=[e for e in w.get_narrative_log() if e["id"]>last and e["kind"]=="player_action"]
    if (guard.last_rejection is not None or sim.player_steps_completed!=before+1
        or len(added)!=1 or added[0]["text"]!=action or added[0]["actor"]!=w.player_name):
        raise ValueError("Native local human step was rejected or did not complete exactly once")
    return {"action":action,"minute":w.clock_minutes,"human_steps":sim.player_steps_completed}
