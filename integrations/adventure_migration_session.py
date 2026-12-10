"""Actual local native Adventure rehearsal from the combined migration plan.

Diagnostic ONLY: no macro-world invented for a missing polity mapping,
no canonical activation, no archive replacement or real provider calls.
The old source and unresolved actors remain private and immutable.
"""
from __future__ import annotations
from core.turns import digest
from integrations.canon_migration_mapping import _seal
from integrations.canon_migration_plan import prepare_plan
from integrations.adventure_migration_assembly import assemble

def review_resume(plan,*,observation,inventory,status,evidence,reviewer,scope):
    if (scope!="synthetic" or digest(plan["packet"])!=plan["hash"]
        or plan["packet"]["status"]!="private_integrated_rehearsal_plan"
        or not isinstance(inventory,list) or len(inventory)>256
        or any(not isinstance(v,str) or not v.strip() or v!=v.strip() or len(v)>256 for v in inventory)
        or any(not isinstance(v,str) or not v.strip() or len(v)>limit
               for v,limit in ((observation,12000),(status,2000),(evidence,2000),(reviewer,500)))):
        raise ValueError("Exact explicit reviewed local resume data required")
    return _seal({"scope":scope,"plan":plan["hash"],"boundary":plan["packet"]["boundary"],
        "observation":observation,"inventory":inventory,"player_status":status,
        "reviewer":reviewer,"evidence":evidence,"status":"private_resume_review",
        "canonical_activation_allowed":False})

def open_rehearsal(capture,identities,geography,routes,physical,plan,resume,*,input_reader,model,scope):
    """Build original human/GM/NPC agents using only reviewed local seed data.

    The caller supplies a trusted offline fixture model. A zero relative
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
    if scope!="synthetic" or not callable(input_reader) or not isinstance(model,runner.RichLocalMockModel):
        raise ValueError("Explicit offline fixture and human reader required")
    p=plan["packet"]
    if plan!=prepare_plan(capture,identities,geography,routes,physical,
            placements=p["placements"],reviewer=p["reviewer"]):
        raise ValueError("Exact integrated plan required")
    q=resume["packet"]
    if resume!=review_resume(plan,observation=q["observation"],inventory=q["inventory"],
            status=q["player_status"],evidence=q["evidence"],reviewer=q["reviewer"],scope=scope):
        raise ValueError("Changed resume review")
    if not p["seeds"] or not any(a["location"]==p["player_location"] for a in p["seeds"]):
        raise ValueError("Diagnostic requires at least one reviewed local NPC")
    # Reuse the qualified structural assembly rather than reconstructing
    # profiles, conditions or map semantics in a second simulator.
    detached,old_guard,old_resources=assemble(capture,identities,geography,routes,physical,plan,scope=scope)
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
        goal=a["goal"],traits=a["traits"],location_name=a["location"],
        tier="hot" if a["location"]==p["player_location"] else "cold",
        formative_memories=a["memories"],relationships=a["relationships"]) for a in p["seeds"]]
    bible=story_state.WorldBible(title="NONCANONICAL: reviewed local migration rehearsal",
        premise="Private synthetic local migration rehearsal. Do not infer missing world facts.",
        starting_location=story_state.StartingLocation(name=p["player_location"],exits={}),
        starting_inventory=q["inventory"],seed_npcs=seeds)
    sim=make_emotional_adventure(model=model,player_act_component=HumanActComponent(input_reader=input_reader),
        bible=bible,scope=scope,physical_context=True,player_name=p["player"],
        max_hot_npcs=max(1,len(seeds)),max_warm_npcs=1,
        reviewed_resume_observation=q["observation"],reviewed_resume_status=q["player_status"])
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
            if rec.location_id!=a["location"] or rec.formative_memories!=a["memories"]:
                raise ValueError("Native actor projection differs")
            if a["location"]==p["player_location"]:
                live=sim.roster.get_live_entity(a["native_name"])
                if live is None or any(m not in extract_entity_memories(live) for m in a["memories"]):
                    raise ValueError("Native personal memory not installed")
        queued=sim.observation_queue.get_all()
        if queued.get(p["player"],[])!=[q["observation"]]:
            raise ValueError("Unexpected player opening observation")
        return sim,resources,guard
    except Exception:
        if guard is not None: guard.close()
        if resources is not None: resources.close()
        sim.stop()
        raise

def close_rehearsal(session):
    sim,resources,guard=session
    guard.close()
    resources.close()
    sim.stop()
