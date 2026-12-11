"""Bundle the original native checkpoints at a stopped Adventure boundary.

The original Adventure Simulation and Deep Time Simulation own their own
state serialization. The only new code here is packaging the adapters'
native states together, validating identity/time, and atomic file storage.
No attempt to serialize running threads, live UI requests or LLM callbacks.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import tempfile

from integrations.adventure_resources import ResourceBinding
from integrations.adventure_routes import Route, RouteBinding
from integrations.adventure_transport import NoticeBinding
from integrations.adventure_macro import MacroBinding


def _json(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,
                      separators=(",",":"),allow_nan=False)


def _digest(value):
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def capture(sim, *, resources, routes, notices, macro, scope):
    """Director-only. Caller guarantees all native workers are quiescent."""
    if scope!="synthetic":
        raise ValueError("Canonical checkpoint not enabled")
    from examples.adventure.adventure_prefab import AdventureSimulation
    from examples.adventure.world_ledger import DEFAULT_WORLD_LEDGER_COMPONENT_KEY
    if not isinstance(sim,AdventureSimulation):
        raise TypeError("Expected original AdventureSimulation")
    world=sim.ledger
    if any(b.world is not world for b in (resources,routes,notices,macro)):
        raise ValueError("All bindings must belong to the same world")
    with world.lock:
        if getattr(world,'_edward_resource_binding',None) is not resources:
            raise ValueError('Saved resources are not the active world stock binding')
        # Capture uses only original component states; no additional agent
        # reconstruction or world advancement. Macro must already be synced.
        macro_state=macro.snapshot()
        res=resources.snapshot()
        native=sim.make_checkpoint_data()
        saved_world=native["game_masters"][sim.game_master.name]["components"]["context_components"][DEFAULT_WORLD_LEDGER_COMPONENT_KEY]
        if saved_world["clock_minutes"]!=world.clock_minutes:
            raise ValueError("Native local checkpoint clock mismatch")
        if res["world"]["clock_minutes"]!=world.clock_minutes:
            raise ValueError("Resource checkpoint clock mismatch")
        # No second copy of the authoritative local world in the envelope.
        res.pop("world")
        payload={"schema":1,"scope":scope,"minute":world.clock_minutes,
                 "player":world.player_name,"native_adventure":native,
                 "resources":res,"routes":routes.snapshot_routes(),
                 "notices":notices.snapshot(),"macro":macro_state,
                 "journeys":routes.journeys.snapshot() if routes.journeys else None,
                 "couriers":routes.journeys.couriers.snapshot() if routes.journeys and routes.journeys.couriers else None,
                 "physical":routes.physical.snapshot() if routes.physical else None}
        if routes.physical and routes.physical.resources is not resources:
            raise ValueError("Physical profile and saved stock ledger differ")
        if routes.journeys and routes.journeys.couriers and routes.journeys.couriers.notices is not notices:
            raise ValueError("Courier and saved notice bindings differ")
        from integrations.adventure_journeys import transit_actors
        if routes.journeys and routes.journeys.policy and routes.journeys.policy.resources is not resources:
            raise ValueError("Journey policy and saved stock ledger differ")
        if routes.journeys is None and transit_actors(world):
            raise ValueError("Missing native scheduled journeys")
        # Own a JSON-safe immutable-by-copy snapshot, no shared mutable references.
        payload=json.loads(_json(payload))
        return {"packet":payload,"sha256":_digest(payload)}


def save(path, checkpoint):
    """Atomic replacement of a private checkpoint file, not a public export."""
    validate(checkpoint)
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=path.name+".",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as file:
            file.write(_json(checkpoint))
            file.flush()
            os.fsync(file.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def validate(checkpoint):
    if (not isinstance(checkpoint,dict) or set(checkpoint)!={"packet","sha256"}
        or not isinstance(checkpoint["packet"],dict)
        or _digest(checkpoint["packet"])!=checkpoint["sha256"]):
        raise ValueError("Changed or invalid checkpoint envelope")
    packet=checkpoint["packet"]
    if (packet.get("schema")!=1 or packet.get("scope")!="synthetic"
        or type(packet.get("minute")) is not int
        or packet["notices"]["minute"]!=packet["minute"]
        or packet["macro"]["minute"]!=packet["minute"]):
        raise ValueError("Inconsistent checkpoint scope or time")
    return packet


def restore(checkpoint, *, factory, scope):
    """Create a fresh matching stopped native AdventureSimulation.

    Never mutate the previous session. Caller supplies a trusted factory
    with the same bible, player identity, model configuration and new human
    input boundary. The original APIs restore agent/GM/roster state.
    No publication occurs and partial restore is discarded on any error.
    """
    if scope!="synthetic":
        raise ValueError("Canonical checkpoint not enabled")
    from examples.adventure.adventure_prefab import AdventureSimulation
    from examples.adventure.world_ledger import DEFAULT_WORLD_LEDGER_COMPONENT_KEY
    packet=validate(checkpoint)
    sim=factory()
    if not isinstance(sim,AdventureSimulation):
        raise TypeError("Expected original AdventureSimulation factory")
    attached=[]
    try:
        if sim.ledger.player_name!=packet["player"]:
            raise ValueError("Fresh player identity differs")
        native=packet["native_adventure"]
        saved_world=native["game_masters"][sim.game_master.name]["components"]["context_components"][DEFAULT_WORLD_LEDGER_COMPONENT_KEY]
        if saved_world["clock_minutes"]!=packet["minute"] or saved_world["player_name"]!=packet["player"]:
            raise ValueError("Native local checkpoint identity/time differs")
        if saved_world.get("knowledge_policy") != sim.ledger.to_dict().get("knowledge_policy"):
            raise ValueError("Incompatible native knowledge policy; explicit migration required")
        if saved_world.get("movement_policy") != sim.ledger.to_dict().get("movement_policy"):
            raise ValueError("Incompatible native movement policy; explicit migration required")
        if saved_world.get("journey_policy") != sim.ledger.to_dict().get("journey_policy"):
            raise ValueError("Incompatible native journey policy; explicit migration required")
        sim.load_from_checkpoint(native)
        restore_native_voice_winners(sim,native,saved_world)
        verify_native_roster(sim,native)
        world=sim.ledger
        if world.clock_minutes!=packet["minute"] or world.player_name!=packet["player"]:
            raise ValueError("Native local restore did not match checkpoint")
        res=ResourceBinding.restore(world,packet["resources"]|{"world":saved_world},
                                   scope=scope,restore_world=False)
        attached.append(res)
        routes=RouteBinding(world,[Route(**r) for r in packet["routes"]],scope=scope)
        attached.append(routes)
        if packet.get("physical") is not None:
            from integrations.adventure_physical import PhysicalBinding
            PhysicalBinding.restore(routes,res,packet["physical"],scope=scope)
        from integrations.adventure_journeys import JourneyBinding,transit_actors
        if packet.get("journeys") is not None:
            JourneyBinding.restore(routes,packet["journeys"],scope=scope,resources=res)
        elif transit_actors(world):
            raise ValueError("Missing native scheduled journeys")
        notices=NoticeBinding.restore(world,packet["notices"],scope=scope,simulation=sim)
        attached.append(notices)
        if packet.get("couriers") is not None:
            from integrations.adventure_couriers import CourierBinding
            CourierBinding.restore(routes.journeys,notices,packet["couriers"],scope=scope)
        macro=MacroBinding.restore(world,packet["macro"],scope=scope)
        attached.append(macro)
        if routes.physical is not None:
            routes.physical.attach_terminal_player(sim)
        return sim,res,routes,notices,macro
    except Exception:
        for binding in reversed(attached):
            binding.close()
        sim.stop()
        raise


def restore_native_voice_winners(sim,native,saved_world):
    """Preserve the exact saved native council winner after component load.

    In the pinned upstream, individual NpcSubMindComponent.set_state calls
    WorldLedger.update_npc_sub_minds without last_winning_voice, which
    recomputes dominance. A later per-voice setter can overwrite the
    already loaded council winner. Restore the authoritative saved value
    through the original ledger API, ONLY when the two saved native copies
    agree and all other restored council fields still match. No inference.
    """
    from examples.adventure.roster_manager import DEFAULT_ROSTER_COMPONENT_KEY
    from examples.adventure.adventure_specific_components import DEFAULT_NPC_SUBMIND_COUNCIL_COMPONENT_KEY
    roster=native["game_masters"][sim.game_master.name]["components"]["context_components"][DEFAULT_ROSTER_COMPONENT_KEY]
    key=DEFAULT_NPC_SUBMIND_COUNCIL_COMPONENT_KEY
    for name,state in roster["live_entity_states"].items():
        council=state["context_components"].get(key)
        if council is None:continue
        saved=saved_world["npcs"].get(name)
        if not isinstance(saved,dict) or not isinstance(council,dict):
            raise ValueError("Missing native NPC council checkpoint")
        winner=saved.get("last_winning_voice")
        if (not isinstance(winner,str) or not winner.strip()
            or council.get("last_winning_voice")!=winner
            or council.get("sub_minds")!=saved.get("sub_minds")):
            raise ValueError("Saved native NPC council and ledger disagree")
        current=sim.ledger.get_npc(name)
        if current is None:raise ValueError("Missing restored native NPC council")
        actual=current.to_dict()
        if (actual["sub_minds"]!=saved["sub_minds"]
            or actual["active_voice_options"]!=saved["active_voice_options"]
            or winner not in current.sub_minds):
            raise ValueError("Native NPC voices changed during restore")
        if actual["last_winning_voice"]!=winner:
            sim.ledger.update_npc_sub_minds(name,last_winning_voice=winner)
        if sim.ledger.get_npc(name).to_dict()!=saved:
            raise ValueError("Native NPC council record did not restore exactly")


def verify_native_roster(sim,native):
    """Verify native restore actually retained actor component state."""
    # Native EntityAgent.set_state logs and skips unknown component keys
    # and catches component errors. Verify the actual restored roster
    # instead of assuming that the factory preserved all NPC capabilities.
    from examples.adventure.roster_manager import DEFAULT_ROSTER_COMPONENT_KEY
    from integrations.adventure_emotions import EMOTIONAL_KEYS
    from examples.adventure.adventure_specific_components import DEFAULT_NPC_SUBMIND_COUNCIL_COMPONENT_KEY
    expected_roster=native["game_masters"][sim.game_master.name]["components"]["context_components"][DEFAULT_ROSTER_COMPONENT_KEY]
    restored_roster=sim.roster.get_state()
    expected_live=expected_roster["live_entity_states"]
    actual_live=restored_roster["live_entity_states"]
    if set(expected_live)!=set(actual_live):
        raise ValueError("Native restored roster identity mismatch")
    for name,state in expected_live.items():
        wanted=state["context_components"]
        actual=actual_live[name]["context_components"]
        if set(wanted)!=set(actual):
            raise ValueError("Native NPC component layout mismatch")
        for key in (*EMOTIONAL_KEYS,DEFAULT_NPC_SUBMIND_COUNCIL_COMPONENT_KEY):
            if key in wanted and _json(wanted[key])!=_json(actual[key]):
                raise ValueError("Native emotional/council component restore mismatch")
