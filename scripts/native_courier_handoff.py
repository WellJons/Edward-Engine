"""Actual physical contact receipt in independent Concordia test environment."""
import argparse
import contextlib
import io
import json
from pathlib import Path
from test_adventure_couriers import CourierTests,ID,R,SECRET
from integrations.adventure_talemate_knowledge import export_received_report

RUN="integration-test-courier-run"

def generate():
    fixture=CourierTests()
    session=fixture.setup_world()
    sim,res,routes,notices,macro=session
    c=routes.journeys.couriers
    try:
        fixture.dispatch(c)
        sim.ledger.advance_clock(30)
        assert c.mission(ID).status=="waiting"
        assert notices.received(R)==""
        sim.ledger.apply_delta({"move_to":"storehouse","advance_minutes":15},
            acting_entity="Tarin",narrative_event="")
        sim.ledger.advance_clock(1)
        delivered=c.mission(ID)
        assert delivered.status=="delivered"
        envelope=export_received_report(notices,run_id=RUN,recipient=R,
            message_id=delivered.receipt,scope="synthetic")
        assert envelope["packet"]["actor"]=="Tarin"
        assert envelope["packet"]["report"]["claim"]==SECRET
        assert envelope["packet"]["report"]["contact"]["courier"]=="Oren"
        return envelope
    finally:
        fixture.close(session)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",required=True)
    parser.add_argument("--treaty",action="store_true",help="Exercise actual native diplomatic choice and remote reaction")
    parser.add_argument("--treaty-mode",choices=("accurate","withhold_terms","false_rejection"),default="accurate")
    args=parser.parse_args()
    if args.treaty_mode!="accurate" and not args.treaty:
        parser.error("--treaty-mode requires --treaty")
    with contextlib.redirect_stdout(io.StringIO()):
        if args.treaty:
            from test_native_turn_review import NativeTurnReviewTests
            packet=NativeTurnReviewTests().exercise_native_treaty_courier(mode=args.treaty_mode)
        else:
            packet=generate()
    Path(args.out).write_text(json.dumps(packet,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print("Native courier arrived, met actual recipient, and produced private receipt.")

if __name__=="__main__":
    main()
