"""Actual original Adventure turn for cross-environment narrator CI."""
from pathlib import Path
import argparse
import contextlib
import io
import json
import os
from core.turns import digest
from integrations.adventure_talemate_scene import export_reviewed_turn,_entry

RUN="integration-test-native-scene"
ACTION="Look at the ferry gate."

def factory(actions=None):
    from examples.adventure import adventure_prefab,runner,story_state
    from concordia.components.agent.human_act_component import HumanActComponent
    root=Path(__file__).resolve().parents[1]
    bible=story_state.WorldBible.from_json_path(str(root/"fixtures"/"adventure"/"frontier_station.json"))
    for seed in bible.seed_npcs:
        if seed.name=="Oren":
            seed.location_name="Watch House"
    def reader(_):
        if not actions: raise AssertionError("Unexpected extra player action")
        return actions.pop(0)
    sim=adventure_prefab.AdventureSimulation(
        model=runner.RichLocalMockModel(),player_name="Diagnostic traveler",
        player_act_component=HumanActComponent(input_reader=reader),
        enable_async_npc_plan=False,bible=bible)
    sim.ledger.expand_location("watch_house",description="Watch house",
                               exits={"west":"Storehouse","south":"River Station"})
    return sim

def generate():
    actions=[ACTION]
    sim=factory(actions)
    resources=routes=notices=macro=None
    try:
        # Attach the same route guard before the human-input turn, not after.
        # This source is a nonmovement action: no movement permission exists.
        from integrations.adventure_routes import Route,RouteBinding
        routes=RouteBinding(sim.ledger,[Route("river_station","watch_house",15),
            Route("watch_house","storehouse",240)],scope="synthetic")
        if os.getenv("EDWARD_REQUIRE_GUARDED_TURNS")=="1":
            assert sim.ledger.to_dict().get("movement_policy")=="guarded-turns-v1"
            assert sim.ledger.to_dict().get("journey_policy")=="scheduled-cold-v1"
        # The original director has an eligible authored beat that depends
        # on the NPCs being present. It is not a public narration source.
        notes=sim.director.notes_for_scene(sim.ledger.player_location_id)
        assert "repair_disagreement" in notes
        sim.play(max_steps=1,verbose=False)
        assert not actions and sim.player_steps_completed==1
        assert routes.last_rejection is None
        assert sim.ledger.player_location_id=="river_station"
        log=sim.ledger.get_narrative_log()
        action=next(e for e in log if e["kind"]=="player_action")
        assert action["text"]==ACTION
        # Diagnostic reviewer admits only the known fixture model's local
        # resolution. In live use a separate actual review is mandatory.
        chosen=[e for e in log if e["id"]>action["id"] and e["kind"]=="scene_resolution"]
        assert chosen
        approved={e["id"]:digest(_entry(e)) for e in chosen}
        # Explicit private/offscreen event after the native turn, so it
        # exists in the source log but must not cross this boundary.
        sim.ledger.record_rumor("OFFSCREEN_PRIVATE_871",source="Diagnostic offscreen",is_warm=True)
        rumor=sim.ledger.get_narrative_log()[-1]
        assert rumor["kind"]=="rumor"
        for rejected in (approved|{rumor["id"]:digest(_entry(rumor))},
                         {chosen[0]["id"]:"0"*64}):
            try:
                export_reviewed_turn(sim,run_id=RUN,action_id=action["id"],
                                     reviewed_hashes=rejected,scope="synthetic")
            except ValueError: pass
            else: raise AssertionError("Unsafe export accepted")
        # Separate, native saved-world boundary: a shipment is still in
        # transit, and one private market report has been delivered.
        from concordia.contrib.components.game_master.stock_flow_ledger import Link
        from integrations.adventure_resources import ResourceBinding
        from integrations.adventure_macro import MacroBinding
        from integrations.adventure_transport import Channel,NoticeBinding
        from integrations.adventure_talemate_knowledge import export_received_report
        from integrations.adventure_checkpoint import capture
        world=sim.ledger
        resources=ResourceBinding(world,scope="synthetic",minutes_per_tick=60)
        macro=MacroBinding(world,minutes_per_cycle=60,scope="synthetic")
        sender="integration-test-market-scribe"
        recipient="integration-test-town-merchant"
        notices=NoticeBinding(world,[Channel(sender,recipient,30)],scope="synthetic",
                              simulation=sim,recipient_entities={recipient:"Tarin"})
        resources.ledger.deposit("fixture:mill","grain",5)
        resources.ledger.add_link(Link("road","fixture:mill","fixture:town","grain",capacity=2,latency=2))
        resources.apply_resolved({"kind":"ship","link":"road","amount":2,"evidence":"fixture:dispatch"})
        # The same joint checkpoint also includes an actual pending NPC
        # journey, paid once from the original native stock ledger.
        from integrations.adventure_journeys import JourneyBinding,transit_id
        from integrations.adventure_travel_policy import TravelPolicy
        sim.roster.hibernate_to_cold("Oren")
        resources.ledger.deposit("npc:oren","food",5)
        resources.ledger.deposit("npc:oren","water",4)
        policy=TravelPolicy(routes,resources,
            [{"origin":"watch_house","destination":"storehouse","mode":"foot",
              "provisions":{"food":2,"water":3}}],
            {"Oren":{"holder":"npc:oren","modes":["foot"]}},scope="synthetic")
        journeys=JourneyBinding(routes,scope="synthetic",policy=policy)
        routes.set_open("river_station","watch_house",False)
        world.advance_clock(60)
        macro.sync()
        message_id=macro.public_market_report(notices,sender=sender,recipient=recipient)
        world.advance_clock(30)
        macro.sync()
        assert resources.ledger.in_transit("grain")==2
        assert world.get_npc("Oren").location_id==transit_id("Oren")
        assert journeys.pending()["Oren"].due>world.clock_minutes
        assert resources.ledger.stock("npc:oren","food")==3
        assert resources.ledger.stock("npc:oren","water")==1
        notice=export_received_report(notices,run_id=RUN,recipient=recipient,
                                      message_id=message_id,scope="synthetic")
        state=digest(sim.ledger.to_dict())
        envelope=export_reviewed_turn(sim,run_id=RUN,action_id=action["id"],
                                      reviewed_hashes=approved,scope="synthetic")
        assert digest(sim.ledger.to_dict())==state
        assert "OFFSCREEN_PRIVATE_871" not in json.dumps(envelope)
        assert "repair_disagreement" not in json.dumps(envelope)
        checkpoint=capture(sim,resources=resources,routes=routes,notices=notices,
                           macro=macro,scope="synthetic")
        assert checkpoint["packet"]["minute"]==envelope["packet"]["minute"]
        return envelope,checkpoint,notice
    finally:
        for binding in (macro,notices,routes,resources):
            if binding: binding.close()
        sim.stop()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",required=True)
    parser.add_argument("--checkpoint",required=True)
    parser.add_argument("--notice",required=True)
    args=parser.parse_args()
    with contextlib.redirect_stdout(io.StringIO()):
        data,checkpoint,notice=generate()
    for path,packet in ((args.out,data),(args.checkpoint,checkpoint),(args.notice,notice)):
        p=Path(path)
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(json.dumps(packet,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print("Native reviewed player turn exported.")

if __name__=="__main__":
    main()
