"""Bounded noncanonical, multi-turn native session rehearsal.

Uses original Adventure play/restore and existing bindings. The model and
reviewer are deterministic fixtures, not a live story or a semantic reviewer.
"""
from pathlib import Path
import argparse
import contextlib
import io
import json

from core.turns import digest
from integrations.adventure_checkpoint import capture,restore
from integrations.adventure_talemate_scene import export_reviewed_turn,_entry
from integrations.adventure_routes import Route,RouteBinding
from integrations.adventure_resources import ResourceBinding
from integrations.adventure_transport import NoticeBinding,Channel
from integrations.adventure_macro import MacroBinding
from integrations.adventure_journeys import JourneyBinding
from integrations.adventure_physical import PhysicalBinding

RUN="integration-test-native-session"
FIRST="Inspect the ferry gate."
INVALID="Observe the brass hinge."
SECOND="Examine the ferry chain."
PRIVATE="REMOTE_PRIVATE_SESSION_478"
REJECTED="UNREVIEWED_MOVEMENT_478"


def factory(actions,*,model=None,embedder=None,diplomacy_fixture=False,player_name="Diagnostic traveler"):
    from examples.adventure import runner,story_state
    from concordia.components.agent.human_act_component import HumanActComponent
    from integrations.adventure_emotions import make_emotional_adventure
    class Model(runner.RichLocalMockModel):
        def sample_text(self,prompt,**kwargs):
            if "Putative Action by" in prompt:
                line=next((x for x in prompt.splitlines()
                           if x.startswith("Putative Action by")), "")
                if player_name in line:
                    if INVALID in line:
                        return json.dumps({"narrative_event":REJECTED,
                            "delta":{"move_to":"north","advance_minutes":15}})
                    if FIRST in line or SECOND in line:
                        text=("The gate has a brass hinge." if FIRST in line
                              else "The ferry chain is intact.")
                        return json.dumps({"narrative_event":text,
                            "delta":{"advance_minutes":5}})
            # Physical state is reviewed separately; the upstream fixture
            # otherwise emits a qualitative player_status on every resolution.
            raw=super().sample_text(prompt,**kwargs)
            if "Putative Action by" in prompt:
                try:
                    data=json.loads(raw)
                    data.get("delta",{}).pop("player_status",None)
                    return json.dumps(data)
                except (ValueError,TypeError,AttributeError):
                    pass
            return raw
    root=Path(__file__).resolve().parents[1]
    bible=story_state.WorldBible.from_json_path(
        str(root/"fixtures"/"adventure"/"frontier_station.json"))
    bible.seed_npcs=[seed for seed in bible.seed_npcs if seed.name!=player_name]
    for seed in bible.seed_npcs:
        if seed.name=="Oren":
            seed.location_name="Watch House"
            if diplomacy_fixture:
                seed.routine=[]
    if diplomacy_fixture:
        bible.seed_npcs.append(story_state.SeedNpc(name="Lio",role_summary="Diagnostic distant clerk",
            goal="Verify reports before committing the archive.",traits="Skeptical and terse",
            location_name="Storehouse",tier="cold",faction="watch"))
    def reader(_):
        if not actions:
            raise AssertionError("Unexpected extra human input")
        return actions.pop(0)
    sim=make_emotional_adventure(model=Model() if model is None else model,
        embedder=embedder,
        player_act_component=HumanActComponent(input_reader=reader),
        bible=bible,scope="synthetic",physical_context=True,player_name=player_name)
    sim.ledger.expand_location("watch_house",description="Watch house",
                               exits={"west":"Storehouse","south":"River Station"})
    if sim.ledger.get_npc("Oren") is not None:
        sim.roster.hibernate_to_cold("Oren")
    return sim


def initial(actions,*,model=None,embedder=None,diplomacy_fixture=False,story_combat=False):
    sim=factory(actions,model=model,embedder=embedder,diplomacy_fixture=diplomacy_fixture)
    w=sim.ledger
    resources=ResourceBinding(w,scope="synthetic",minutes_per_tick=60)
    routes=RouteBinding(w,[Route("river_station","watch_house",15),
                          Route("watch_house","storehouse",240)],scope="synthetic")
    journeys=JourneyBinding(routes,scope="synthetic")
    profiles={
        w.player_name:{"holder":"body:player","abilities":{
            "walk":{"status":"established","source":"fixture:reviewed",
                    "limits":"Local movement only","cost":{}}}},
        "Tarin":{"holder":"body:tarin","abilities":{
            "watch":{"status":"established","source":"fixture:reviewed",
                     "limits":"Local observation only","cost":{}}}},
    }
    if story_combat:
        from integrations.adventure_story_combat import extend_profiles,seed_resources
        extend_profiles(profiles,w.player_name)
    PhysicalBinding(routes,resources,profiles,scope="synthetic")
    if story_combat:seed_resources(resources)
    notices=NoticeBinding(w,[Channel("integration-test-session-s","integration-test-session-r",30)],
        scope="synthetic",simulation=sim,recipient_entities={"integration-test-session-r":"Tarin"})
    macro=MacroBinding(w,scope="synthetic",minutes_per_cycle=60)
    resources.ledger.deposit("body:player","food",4)
    notices.send(sender="integration-test-session-s",recipient="integration-test-session-r",
                 claim=PRIVATE,evidence="fixture:private")
    return sim,resources,routes,notices,macro


def close(session):
    sim,resources,routes,notices,macro=session
    for binding in (macro,notices,routes,resources):
        binding.close()
    sim.stop()


def snapshot(session):
    sim,resources,routes,notices,macro=session
    macro.sync()
    return capture(sim,resources=resources,routes=routes,notices=notices,
                   macro=macro,scope="synthetic")


def turn(session,action,actions,*,reject=False):
    sim,resources,routes,notices,macro=session
    before=sim.player_steps_completed
    sim.play(max_steps=before+1,verbose=False)
    assert not actions and sim.player_steps_completed==before+1
    if reject:
        assert routes.last_rejection is not None
        assert REJECTED not in str(sim.ledger.get_narrative_log())
        assert sim.ledger.player_location_id=="river_station"
        return None
    assert routes.last_rejection is None
    log=sim.ledger.get_narrative_log()
    a=[e for e in log if e["kind"]=="player_action"][-1]
    assert a["text"]==action
    chosen=[e for e in log if e["id"]>a["id"] and e["kind"]=="scene_resolution"]
    # This is intentionally a fixture-only review of the exact known source.
    assert chosen
    hashes={e["id"]:digest(_entry(e)) for e in chosen}
    envelope=export_reviewed_turn(sim,run_id=RUN,action_id=a["id"],
                                  reviewed_hashes=hashes,scope="synthetic")
    assert PRIVATE not in json.dumps(envelope)
    return envelope


def generate(*,rollover=False):
    actions=[FIRST]
    s=initial(actions)
    try:
        first=turn(s,FIRST,actions)
        if rollover:
            # Fill the original native journal, not a fabricated JSON log.
            # All filler entries are private director diagnostics.
            for i in range(1999-len(s[0].ledger.get_narrative_log())):
                s[0].ledger.append_narrative_entry(kind='diagnostic_private',actor='Fixture',text=f'PRIVATE_ARCHIVE_FILLER_{i}')
        checkpoint=snapshot(s)
    finally:
        close(s)
    bad_actions=[INVALID]
    bad=restore(checkpoint,factory=lambda:factory(bad_actions),scope="synthetic")
    try:
        turn(bad,INVALID,bad_actions,reject=True)
        try:
            snapshot(bad)
        except ValueError:
            pass
        else:
            raise AssertionError("Rejected branch could be saved")
    finally:
        close(bad)
    # Resume from the original approved boundary, not from rejected state.
    actions=[SECOND]
    s=restore(checkpoint,factory=lambda:factory(actions),scope="synthetic")
    try:
        assert s[0].player_steps_completed==first["packet"]["revision"]
        if rollover:
            for i in range(100):
                s[0].ledger.append_narrative_entry(kind="diagnostic_private",actor="Fixture",text=f"PRIVATE_ARCHIVE_ROLLOVER_{i}")
        second=turn(s,SECOND,actions)
        final=snapshot(s)
        assert second["packet"]["revision"]==first["packet"]["revision"]+1
        assert second["packet"]["minute"]>first["packet"]["minute"]
        assert s[1].ledger.stock("body:player","food")==4
        assert INVALID not in str(s[0].ledger.get_narrative_log())
        assert REJECTED not in str(s[0].ledger.get_narrative_log())
        if rollover:
            log=s[0].ledger.get_narrative_log()
            assert len(log)==2000 and log[0]["id"]>first["packet"]["action"]["id"]
        return {"first_world":checkpoint,"first_turn":first,
                "world":final,"turns":[first,second]}
    finally:
        close(s)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",required=True)
    parser.add_argument("--rollover",action="store_true")
    args=parser.parse_args()
    with contextlib.redirect_stdout(io.StringIO()):
        data=generate(rollover=args.rollover)
    p=Path(args.out)
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print("Two native turns with rejected branch and restored boundary exported.")

if __name__=="__main__":
    main()
