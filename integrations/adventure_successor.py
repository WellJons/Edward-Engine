"""Private successor handoff: original NPC identity and native memory.

The old control session remains terminal. This is the first migration
boundary, not a playable replacement simulation. No world reset or
inheritance from the deceased protagonist. All material stays private
until a new perspective is independently reviewed.
"""
from __future__ import annotations
import copy
from core.turns import digest
from integrations.adventure_talemate_checkpoint import native_journal
from integrations.adventure_turn_review import prepare_successor,_native_ledger,model_profile

def _seal(p):
    p=copy.deepcopy(p)
    return {"packet":p,"hash":digest(p)}

def prepare_handoff(world,*,selection,scope):
    """Bind the existing NPC's exact saved components, without rehydrating.

    In particular, do not generate a catch-up scene or copy the deceased
    player's memory, GM journal, inventory, abilities or controller.
    Cold NPCs need an existing real saved component state.
    """
    from examples.adventure.roster_manager import DEFAULT_ROSTER_COMPONENT_KEY
    from concordia.components.agent.memory import DEFAULT_MEMORY_COMPONENT_KEY
    from integrations.adventure_emotions import EMOTIONAL_KEYS
    if scope!="synthetic":
        raise ValueError("Synthetic successor handoff only")
    p,log=native_journal(world)
    if model_profile(p)!={"mode":"fixture"}:
        raise ValueError("Only fixture world handoff qualified")
    actor=selection["packet"]["successor"]
    if selection!=prepare_successor(world,successor=actor,scope=scope):
        raise ValueError("Changed or stale successor selection")
    ledger=_native_ledger(p)
    npc=ledger["npcs"][actor]
    gm=[m["components"]["context_components"] for m in p["native_adventure"]["game_masters"].values()
        if DEFAULT_ROSTER_COMPONENT_KEY in m["components"]["context_components"]]
    if len(gm)!=1:
        raise ValueError("Expected one native roster")
    roster=gm[0][DEFAULT_ROSTER_COMPONENT_KEY]
    live=roster["live_entity_states"].get(actor)
    if npc["tier"]=="cold":
        if live is not None:
            raise ValueError("Cold successor cannot also be live")
        state=npc.get("cold_state")
    else:
        state=live
    if not isinstance(state,dict) or not isinstance(state.get("context_components"),dict):
        raise ValueError("Successor needs an existing native personal checkpoint")
    components=state["context_components"]
    memory=components.get(DEFAULT_MEMORY_COMPONENT_KEY)
    if not isinstance(memory,dict) or memory.get("buffer")!=[]:
        raise ValueError("Successor needs committed native memory at stopped boundary")
    if any(k not in components for k in EMOTIONAL_KEYS):
        raise ValueError("Incomplete native successor psychological state")
    physical=p.get("physical") or {}
    own_profile=physical.get("profiles",{}).get(actor)
    own_injuries=[i for i in physical.get("injuries",[]) if i["actor"]==actor]
    # The current upstream physical restore interprets historical controller
    # flags by current identity. Preserve original attempts and reactions,
    # never silently rewrite them; a later migration must make that epoch-aware.
    controller_history=[x["id"] for k in ("attempts","reactions") for x in physical.get(k,[])
        if x["actor"] in (actor,p["player"])]
    identity={k:copy.deepcopy(npc[k]) for k in ("name","role_summary","goal","traits",
        "relationships","formative_memories","secret","wound","faction","location_id","tier",
        "sub_minds","active_voice_options","last_winning_voice")}
    return _seal({"scope":scope,"world":world["sha256"],"selection":selection["sha256"],
        "previous_player":p["player"],"actor":actor,"minute":p["minute"],
        "identity":identity,"memory":memory,"emotional_state":{k:components[k] for k in EMOTIONAL_KEYS},
        "own_physical_profile":own_profile,"own_injuries":own_injuries,
        "historical_controller_receipts":controller_history,
        "status":"private_handoff_prepared","controller_migrated":False,"publication_allowed":False})

def build_detached_human(world,handoff,*,selection,input_reader,scope,embedder=None):
    """Use original PlayerEntity with a human acting component and own memory.

    Detached bus: no world subscription, no opening scene and no automatic
    personal disclosure. The returned entity is not registered in the live
    GM, scheduler, roster or narrative archive. The caller owns its bus.
    """
    from concordia.components.agent.human_act_component import HumanActComponent
    from concordia.components.agent.memory import DEFAULT_MEMORY_COMPONENT_KEY
    from concordia.contrib.pubsub.topics import TopicBus
    from examples.adventure.adventure_prefab import build_player_entity,default_embedder
    if scope!="synthetic" or not callable(input_reader):
        raise ValueError("Explicit detached human input component required")
    if handoff!=prepare_handoff(world,selection=selection,scope=scope):
        raise ValueError("Changed or stale private successor handoff")
    p=handoff["packet"]
    bus=TopicBus()
    try:
        human=build_player_entity(p["actor"],embedder=embedder or default_embedder,
            bus=bus,act_component=HumanActComponent(input_reader=input_reader))
        memory=human.get_component(DEFAULT_MEMORY_COMPONENT_KEY)
        memory.set_state(copy.deepcopy(p["memory"]))
        if digest(memory.get_state())!=digest(p["memory"]):
            raise ValueError("Native successor memory transfer differs")
        return human,bus
    except Exception:
        bus.close()
        raise
