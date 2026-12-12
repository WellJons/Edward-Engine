"""One stopped native ledger rehearsal for all reviewed migration layers.

Original WorldLedger, NpcRecord, RouteBinding, StockFlowLedger and
PhysicalBinding are used. No GM, agent inference, scheduler, public
narration or canonical activation. Unresolved actors remain in the
private source and plan. Native default inner voices are diagnostic only.
"""
from core.turns import digest
from integrations.canon_migration_plan import prepare_plan,native_traits
from integrations.adventure_migration_topology import build_topology

def assemble(capture,identities,geography,routes,physical,plan,*,scope,notion_profiles=None):
    from examples.adventure.world_ledger import NpcRecord,NpcTier
    from integrations.adventure_resources import ResourceBinding
    from integrations.adventure_physical import PhysicalBinding
    if scope!="synthetic":
        raise ValueError("Detached structural rehearsal only")
    p=plan["packet"]
    if plan!=prepare_plan(capture,identities,geography,routes,physical,
            placements=p["placements"],reviewer=p["reviewer"],notion_profiles=notion_profiles,player_physical=p.get("player_physical")):
        raise ValueError("Changed integrated migration plan")
    world,guard=build_topology(capture,geography,routes,identities,scope=scope)
    resources=None
    try:
        # Cold records are not active model-driven entities. We do not
        # pretend that native synthesized voices are recovered canon.
        profiles={}
        for seed in p["seeds"]:
            world.register_npc(NpcRecord(name=seed["native_name"],
                role_summary=seed["role_summary"],goal=seed["goal"],traits=native_traits(seed),
                location_id=seed["location"],tier=NpcTier.COLD,
                relationships=seed["relationships"],formative_memories=seed["memories"]))
            if seed["profile"] is not None:
                profiles[seed["native_name"]]=seed["profile"]["packet"]["profile"]
        human=p.get("player_physical")
        if human is not None:profiles[p["player"]]=human["profile"]["packet"]["profile"]
        resources=ResourceBinding(world,scope=scope)
        binding=PhysicalBinding(guard,resources,profiles,scope=scope) if profiles else None
        if binding is None and any(s["conditions"] for s in p["seeds"]):
            raise ValueError("Prior conditions require a reviewed physical profile in this rehearsal")
        physical_seeds=list(p["seeds"])
        if human is not None:physical_seeds.append({"native_name":p["player"],"conditions":human["conditions"]})
        for seed in physical_seeds:
            for condition in seed["conditions"]:
                c=condition["packet"]
                ident="integration-test-prior-"+digest([capture["hash"],c["actor"],c["field"]])[:40]
                binding.record_condition(id=ident,actor=seed["native_name"],kind="prior_condition",
                    origin="legacy:"+c["source_hash"],description=c["description"],blocks=c["blocks"],
                    prevents_movement=c["prevents_movement"],evidence=c["evidence"],
                    min_recovery_minutes=c["min_recovery_minutes"])
        actual=world.to_dict()
        if (set(actual["npcs"])!={s["native_name"] for s in p["seeds"]}
            or actual["player_name"]!=p["player"] or actual["player_location_id"]!=p["player_location"]
            or actual["narrative_log"] or world.clock_minutes!=0):
            raise ValueError("Integrated structural native state differs")
        for seed in p["seeds"]:
            npc=world.get_npc(seed["native_name"])
            if (npc.location_id!=seed["location"] or npc.tier!=NpcTier.COLD
                or npc.formative_memories!=seed["memories"] or npc.relationships!=seed["relationships"]
                or npc.goal!=seed["goal"] or npc.traits!=native_traits(seed) or npc.role_summary!=seed["role_summary"]):
                raise ValueError("Native personal card projection differs")
        return world,guard,resources
    except Exception:
        guard.close()
        if resources is not None:
            resources.close()
        world.bus.close()
        raise
