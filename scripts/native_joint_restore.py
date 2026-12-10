"""Independent Concordia restore of the actual Talemate-paired snapshot."""
import argparse
import json
from pathlib import Path
from integrations.adventure_talemate_checkpoint import validate_pair
from integrations.adventure_checkpoint import restore
from integrations.adventure_journeys import transit_id
from scripts.native_scene_handoff import factory

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--input",required=True)
    args=parser.parse_args()
    pair=validate_pair(json.loads(Path(args.input).read_text(encoding="utf-8")))
    sim,stock,routes,notices,macro=restore(pair["world"],factory=factory,scope="synthetic")
    try:
        world=sim.ledger
        assert routes.journeys is not None
        trip=routes.journeys.pending()["Oren"]
        assert world.get_npc("Oren").location_id==transit_id("Oren")
        assert world.clock_minutes==pair["world"]["packet"]["minute"]
        assert not routes.routes[("river_station","watch_house")].open
        assert stock.ledger.in_transit("grain")==2
        assert stock.ledger.stock("npc:oren","food")==3
        assert stock.ledger.stock("npc:oren","water")==1
        assert "prices" in notices.received("integration-test-town-merchant")
        remaining=trip.due-world.clock_minutes
        assert remaining>1
        world.advance_clock(remaining-1)
        assert world.get_npc("Oren").location_id==transit_id("Oren")
        world.advance_clock(1)
        macro.sync()
        assert world.get_npc("Oren").location_id=="storehouse"
        assert not routes.journeys.pending()
        assert stock.ledger.stock("fixture:town","grain")==2
        assert stock.ledger.stock("npc:oren","food")==3
        assert stock.ledger.stock("npc:oren","water")==1
        assert stock.ledger.is_conserved()
        assert not routes.routes[("river_station","watch_house")].open
        assert "Oren arrived." not in str(sim.observation_queue.get_all().get(world.player_name,[]))
        print("Native paired world restored; actual NPC journey completed once, provisions unchanged, shipment delivered.")
    finally:
        for binding in (macro,notices,routes,stock):
            binding.close()
        sim.stop()

if __name__=="__main__":
    main()
