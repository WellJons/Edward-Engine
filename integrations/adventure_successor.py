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
    from concordia.components.game_master.make_observation import DEFAULT_MAKE_OBSERVATION_COMPONENT_KEY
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
    archived=roster.get("archived_memories",{}).get(actor,[]) if npc["tier"]=="cold" else []
    pending=gm[0][DEFAULT_MAKE_OBSERVATION_COMPONENT_KEY]["queue"].get(actor,[])
    if any(not isinstance(items,list) or any(not isinstance(x,str) for x in items)
        for items in (archived,pending)):
        raise ValueError("Invalid native successor archive or pending observations")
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
        "identity":identity,"memory":memory,"archived_memories":archived,
        "pending_observations":pending,"emotional_state":{k:components[k] for k in EMOTIONAL_KEYS},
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
    from examples.adventure.roster_manager import extract_entity_memories,add_memory_direct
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
        # Match native cold rehydration archive merge, but do not generate
        # a catch-up scene or prematurely deliver queued observations.
        existing=set(extract_entity_memories(human))
        for text in p["archived_memories"]:
            if text not in existing:
                add_memory_direct(human,text)
                existing.add(text)
        return human,bus
    except Exception:
        bus.close()
        raise


def review_perspective(world,handoff,*,selection,reviewed_hashes,reviewer,scope,embedder=None):
    """Export a bounded explicitly reviewed subset of this person's memory.

    No raw checkpoint, global journal, emotional state, old player history,
    private evidence or inferred public knowledge enters the narrator.
    The reviewer must confirm that each selected memory may be recalled
    from the successor's actual viewpoint. A memory is a belief or
    recollection, not an authoritative external fact.
    """
    from examples.adventure.roster_manager import extract_entity_memories
    if (scope!="synthetic" or not isinstance(reviewer,str) or not reviewer.strip()
        or len(reviewer)>500 or not isinstance(reviewed_hashes,list)
        or len(reviewed_hashes)>12 or any(not isinstance(h,str) for h in reviewed_hashes)
        or len(set(reviewed_hashes))!=len(reviewed_hashes)):
        raise ValueError("Explicit bounded private perspective review required")
    human,bus=build_detached_human(world,handoff,selection=selection,
        input_reader=lambda _: (_ for _ in ()).throw(RuntimeError("No human turn during perspective review")),
        scope=scope,embedder=embedder)
    try:
        by_hash={digest(m):m for m in extract_entity_memories(human)}
        if any(h not in by_hash or not by_hash[h].strip() or len(by_hash[h])>2000 for h in reviewed_hashes):
            raise ValueError("Expected exact reviewed successor memory only")
        p=handoff["packet"]
        return _seal({"scope":scope,"world":world["sha256"],"handoff":handoff["hash"],
            "actor":p["actor"],"minute":p["minute"],
            "memories":[{"hash":h,"text":by_hash[h]} for h in reviewed_hashes],
            "status":"reviewed_private_perspective","publication_allowed":False})
    finally:
        bus.close()


def stage_ledger_projection(world,*,selection,handoff,inventory,status,reviewer,scope):
    """Prepare a private native ledger identity projection, not a live session.

    Adventure stores human inventory/status separately from NPC records.
    These values require exact independent review of the successor's own
    belongings and condition; missing data is not inherited from the old
    protagonist. A retired technical identity keeps original death and
    physical receipt references valid. The old player archive and NPC
    identity stay in the private migration receipt, never in model prose.
    Native bus/GM/scheduler bindings are NOT reconfigured by this function.
    """
    from integrations.adventure_control_history import KEY,stage_history
    from examples.adventure.world_ledger import NpcRecord,NpcTier
    if (scope!="synthetic" or not isinstance(inventory,list) or len(inventory)>256
        or any(not isinstance(x,str) or not x.strip() or len(x)>256 for x in inventory)
        or not isinstance(status,str) or not status.strip() or len(status)>2000
        or not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>500):
        raise ValueError("Explicit independently reviewed successor belongings and condition required")
    history=stage_history(world,selection=selection,handoff=handoff,scope=scope)
    p=world["packet"]
    old=p["player"]
    actor=handoff["packet"]["actor"]
    ledger=copy.deepcopy(_native_ledger(p))
    npc=ledger["npcs"].pop(actor)
    if old in ledger["npcs"]:
        raise ValueError("Former player already has a conflicting NPC identity")
    death=next(d for d in p["physical"]["deaths"] if d["actor"]==old)
    retired=NpcRecord(name=old,role_summary="Retired former player identity",
        goal="No active goals: deceased.",traits="Technical terminal record; not an acting NPC.",
        location_id=death["place"],tier=NpcTier.DEAD)
    ledger["npcs"][old]=retired.to_dict()
    receipt={"former":old,"successor":actor,"minute":p["minute"],
        "former_location":ledger["player_location_id"],
        "former_inventory":copy.deepcopy(ledger["player_inventory"]),
        "former_status":ledger["player_status"],"former_world":world["sha256"],
        "successor_npc_record":npc,"successor_inventory":copy.deepcopy(inventory),
        "successor_status":status,"reviewer":reviewer}
    ledger.update(player_name=actor,player_location_id=npc["location_id"],
        player_inventory=copy.deepcopy(inventory),player_status=status)
    ledger["world_facts"][KEY]=history["packet"]["anchor"]
    ledger["world_facts"]["edward.successor.retirement."+digest({"former":old,"world":world["sha256"]})]=digest(receipt)
    return _seal({"scope":scope,"base":world["sha256"],"handoff":handoff["hash"],
        "actor":actor,"ledger":ledger,"physical":history["packet"]["physical"],
        "receipt":receipt,"history":history["hash"],"status":"ledger_projection_prepared",
        "controller_migrated":False,"publication_allowed":False})
