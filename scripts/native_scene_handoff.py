"""Actual original Adventure turn for cross-environment narrator CI."""
from pathlib import Path
import argparse
import contextlib
import io
import json
from core.turns import digest
from integrations.adventure_talemate_scene import export_reviewed_turn,_entry

RUN="integration-test-native-scene"
ACTION="Look at the ferry gate."

def generate():
    from examples.adventure import adventure_prefab,runner,story_state,roster_manager
    from concordia.components.agent.human_act_component import HumanActComponent
    root=Path(__file__).resolve().parents[1]
    bible=story_state.WorldBible.from_json_path(str(root/"fixtures"/"adventure"/"frontier_station.json"))
    actions=[ACTION]
    def reader(_):
        if not actions: raise AssertionError("Unexpected extra player action")
        return actions.pop(0)
    sim=adventure_prefab.AdventureSimulation(
        model=runner.RichLocalMockModel(),player_name="Diagnostic traveler",
        player_act_component=HumanActComponent(input_reader=reader),
        enable_async_npc_plan=False,bible=bible)
    try:
        # The original director has an eligible authored beat that depends
        # on the NPCs being present. It is not a public narration source.
        notes=sim.director.notes_for_scene(sim.ledger.player_location_id)
        assert "repair_disagreement" in notes
        sim.play(max_steps=1,verbose=False)
        assert not actions and sim.player_steps_completed==1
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
        state=digest(sim.ledger.to_dict())
        envelope=export_reviewed_turn(sim,run_id=RUN,action_id=action["id"],
                                      reviewed_hashes=approved,scope="synthetic")
        assert digest(sim.ledger.to_dict())==state
        assert "OFFSCREEN_PRIVATE_871" not in json.dumps(envelope)
        assert "repair_disagreement" not in json.dumps(envelope)
        return envelope
    finally:
        sim.stop()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",required=True)
    args=parser.parse_args()
    with contextlib.redirect_stdout(io.StringIO()):
        data=generate()
    p=Path(args.out)
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print("Native reviewed player turn exported.")

if __name__=="__main__":
    main()
