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


def generate():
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
    macro=MacroBinding(world,minutes_per_cycle=60,scope="synthetic")
    notice=NoticeBinding(world,[Channel(S,R,30),Channel(S,OTHER,15)],
                         scope="synthetic",simulation=sim,
                         recipient_entities={R:"Tarin",OTHER:"Mera"})
    try:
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
    args=parser.parse_args()
    with contextlib.redirect_stdout(io.StringIO()):
        packet=generate()
    path=Path(args.out)
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(packet,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print("Native received-report handoff created; no other actor's information exported.")


if __name__=="__main__":
    main()
