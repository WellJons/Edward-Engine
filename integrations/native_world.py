"""Upstream-first world foundation, independent of the legacy SQL simulator.

Only fictional diagnostic worlds may be constructed for now. Concordia owns
the simulation, GM, world variables, clock, locations, agents and inventory.
The small adapter selects and configures those components; it is not another
world scheduler. No database or Notion credentials are needed.
"""
from __future__ import annotations

from datetime import datetime
import math

GM = "integration-test-world-master"


def build_world(*, model, embedder, scope, actors, locations, positions,
                start_time, facts, resources, simultaneous=False):
    if scope != "synthetic":
        raise ValueError("Native world migration not approved for canonical play")
    if (not isinstance(actors, dict) or not 1 <= len(actors) <= 12
        or any(not isinstance(a, str) or not a.startswith("integration-test-")
               or a == GM or not isinstance(goal, str) for a, goal in actors.items())
        or not isinstance(locations, dict) or not locations
        or any(not isinstance(k, str) or not k or not isinstance(v, str)
               for k, v in locations.items())
        or set(positions) != set(actors) or not all(p in locations for p in positions.values())
        or set(resources) != set(actors)):
        raise ValueError("Invalid synthetic roster, locations or initial resources")
    if not isinstance(facts, dict) or any(not isinstance(k,str) or not isinstance(v,str)
                                          for k,v in facts.items()):
        raise ValueError("World facts must be explicit string values")
    start = datetime.fromisoformat(start_time)
    if start.tzinfo is not None:
        raise ValueError("Use a fictional local calendar time")
    items = set(next(iter(resources.values())))
    if not items or any(set(row) != items for row in resources.values()):
        raise ValueError("Resource types must be defined for every participant")
    if any(not isinstance(k, str) or not k for k in items):
        raise ValueError("Invalid resource type")
    if any(type(n) is not int or n < 0 for row in resources.values() for n in row.values()):
        raise ValueError("Resource quantities must be nonnegative integers")

    from concordia.components.game_master import inventory, world_state
    from concordia.environment.engines import sequential, simultaneous as simultaneous_engine
    from concordia.prefabs.entity import basic_with_plan
    from concordia.prefabs.game_master import situated_in_time_and_place
    from concordia.prefabs.simulation import generic
    from concordia.typing import prefab

    class ResolvedInventory(inventory.Inventory):
        """Use upstream storage/apply; do not infer payments from attempted prose.

        Automatic upstream inventory inference operates on RESOLVE pre_act.
        It may infer unmatched gains or invent missing amounts. Until a
        reviewed resource effect is available, this component only exposes
        the authoritative inventory to the GM.
        """
        def pre_act(self, action_spec):
            return self.get_pre_act_value()

    stock = ResolvedInventory(
        model=model,
        item_type_configs=[inventory.ItemTypeConfig(name=k, minimum=0, force_integer=True)
                           for k in sorted(items)],
        player_initial_endowments=resources,
        clock_now=lambda: start,
        financial=False,
    )
    site = world_state.Locations(
        model=model, entity_names=list(actors), prompt="; ".join(
            k + ": " + v for k,v in locations.items()),
        initial_locations=positions, valid_locations=list(locations))
    site.set_state({"locations": dict(locations), "entity_locations": dict(positions),
                    "latest_action_spec": None})
    config = prefab.Config(
        prefabs={"planner": basic_with_plan.Entity(),
                 "world": situated_in_time_and_place.GameMaster()},
        instances=[
            prefab.InstanceConfig(prefab="planner", role=prefab.Role.ENTITY,
                                  params={"name": actor, "goal": goal})
            for actor,goal in actors.items()
        ] + [prefab.InstanceConfig(
            prefab="world", role=prefab.Role.GAME_MASTER,
            params={"name": GM, "start_time": start_time,
                    "clock_description": "Use ISO YYYY-MM-DD HH:MM; time must not go backwards.",
                    "locations": "; ".join(k + ": " + v for k,v in locations.items()),
                    "extra_components": {"locations": site, "resources": stock}}
        )],
        default_premise="A fictional diagnostic world. Respect established facts and resources; "
                        "do not invent actions for absent participants.",
        default_max_steps=4)
    engine = simultaneous_engine.Simultaneous() if simultaneous else sequential.Sequential()
    sim = generic.Simulation(config=config, model=model, embedder=embedder, engine=engine)
    sim.set_component_dynamic_state(GM, "world_state", "state", dict(facts))
    return sim


def transfer(sim, *, sender, recipient, item, quantity):
    """Apply one explicitly resolved transfer using the original Inventory API.

    This is a general resource invariant, not an NPC motivation or a second
    economy. No LLM-generated text is accepted as evidence of a transfer.
    The caller must establish consent, accessibility and event provenance.
    """
    if sender == recipient or type(quantity) is not int or quantity < 1:
        raise ValueError("Invalid resource transfer")
    gm = sim.get_game_masters()[0]
    stock = gm.get_component("resources")

    def effect(state):
        if sender not in state or recipient not in state or item not in state[sender]:
            raise ValueError("Unknown resource or holder")
        if state[sender][item] < quantity:
            raise ValueError("Insufficient resources")
        state[sender][item] -= quantity
        state[recipient][item] += quantity
        return state

    stock.apply(effect)


def view_state(sim):
    """Director-only technical view; never send it to an NPC or player."""
    gm = sim.get_game_masters()[0]
    return {
        "time": gm.get_component("generative_clock").get_state()["time"],
        "positions": gm.get_component("locations").get_dynamic_state()["entity_locations"],
        "facts": gm.get_component("world_state").get_dynamic_state()["state"],
        "resources": {a.name: gm.get_component("resources").get_player_inventory(a.name)
                      for a in sim.get_entities()},
    }
