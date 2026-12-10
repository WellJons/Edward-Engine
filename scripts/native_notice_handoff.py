"""Generate one synthetic cross-engine handoff from the actual native engines."""
from __future__ import annotations

import argparse
import contextlib
import io
import json
from pathlib import Path

from integrations.adventure_macro import MacroBinding
from integrations.adventure_transport import Channel,NoticeBinding
from integrations.adventure_talemate_knowledge import export_received_report

RUN="integration-test-perspective-bridge"
S="integration-test-market-scribe"
R="integration-test-town-merchant"
OTHER="integration-test-watch-officer"


def generate(kind="market"):
    from examples.adventure import adventure_prefab,runner,story_state
    from concordia.components.agent.human_act_component import HumanActComponent
    root=Path(__file__).resolve().parents[1]
    bible=story_state.WorldBible.from_json_path(
        str(root/"fixtures"/"adventure"/"frontier_station.json"))
    sim=adventure_prefab.AdventureSimulation(
        model=runner.RichLocalMockModel(),player_name="Diagnostic traveler",
        player_act_component=HumanActComponent(input_reader=lambda _: "Look."),
        enable_async_npc_plan=False,bible=bible)
    world=sim.ledger
    macro=MacroBinding(world,minutes_per_cycle=60,scope="synthetic",
        treaties_enabled=(kind=="politics"))
    notice=NoticeBinding(world,[Channel(S,R,30),Channel(S,OTHER,15)],
                         scope="synthetic",simulation=sim,
                         recipient_entities={R:"Tarin",OTHER:"Mera"})
    try:
        if kind=="politics":
            from examples.deep_time.world import publishing
            planet=macro._context.planet
            polity,partner,third=sorted(planet.civ.polities)
            names={k:p.name for k,p in planet.civ.polities.items()}
            assert planet.treaties.propose(polity,partner,names,tick=0) is not None
            assert planet.treaties.answer(partner,True,tick=0) is not None
            assert planet.treaties.propose(third,polity,names,tick=0) is not None
            planet.civ.polities[polity].food_ratio=0.6
            publishing.publish_state(macro._context.bus,planet,"Diagnostic generation 0")
            public=macro.public_treaty_report(notice,sender=S,recipient=R)
            # In this synthetic fixture the same scribe is an authorized
            # official; separate recipients and delays still apply.
            private=macro.dispatch_polity_crisis(notice,
                macro.polity_crisis_review(polity,scope="synthetic"),polity=polity,
                sender=S,recipient=OTHER,authorized_sender=S,scope="synthetic")
            def export(recipient,message):
                return export_received_report(notice,run_id=RUN,recipient=recipient,
                    message_id=message,scope="synthetic")
            world.advance_clock(15)
            crisis=export(OTHER,private)
            try:
                export(R,public)
            except ValueError:
                pass
            else:
                raise AssertionError("Undelivered public record exported")
            world.advance_clock(15)
            treaty=export(R,public)
            assert names[third] not in treaty["packet"]["report"]["claim"]
            assert "famine" not in treaty["packet"]["report"]["claim"]
            assert "embargoes" not in crisis["packet"]["report"]["claim"]
            return {"treaty":treaty,"crisis":crisis}
        if kind!="market":
            raise ValueError("Unknown fixture")
        world.advance_clock(60)
        macro.sync()
        report=macro.public_market_report(notice,sender=S,recipient=R)
        secret=notice.send(sender=S,recipient=OTHER,claim="PRIVATE_WATCH_ONLY_761",
                           evidence="fixture:private-watch")
        def export(recipient,message):
            return export_received_report(notice,run_id=RUN,recipient=recipient,
                                          message_id=message,scope="synthetic")
        try:
            export(R,report)
        except ValueError:
            pass
        else:
            raise AssertionError("Undelivered report exported")
        world.advance_clock(30)
        assert "PRIVATE_WATCH_ONLY_761" in notice.received(OTHER)
        try:
            export(R,secret)
        except ValueError:
            pass
        else:
            raise AssertionError("Other actor's report exported")
        envelope=export(R,report)
        assert "prices" in envelope["packet"]["report"]["claim"]
        assert "PRIVATE_WATCH_ONLY_761" not in json.dumps(envelope)
        assert envelope["packet"]["actor"]=="Tarin"
        return envelope
    finally:
        notice.close()
        macro.close()
        sim.stop()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",required=True)
    parser.add_argument("--kind",choices=("market","politics"),default="market")
    args=parser.parse_args()
    with contextlib.redirect_stdout(io.StringIO()):
        packet=generate(args.kind)
    path=Path(args.out)
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(packet,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print("Native received-report handoff created; no other actor's information exported.")


if __name__=="__main__":
    main()
