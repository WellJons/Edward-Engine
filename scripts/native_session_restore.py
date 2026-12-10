"""Verify independent world continuation after a cumulative native Talemate save."""
import argparse
import contextlib
import io
import json
from pathlib import Path
from integrations.adventure_talemate_checkpoint import validate_session
from integrations.adventure_checkpoint import restore,capture
from scripts.native_session_rehearsal import factory,close,PRIVATE,REJECTED,INVALID

def verify(pair):
    data=validate_session(pair)
    actions=["Look at the ferry gate."]
    s=restore(data["world"],factory=lambda:factory(actions),scope="synthetic")
    sim,resources,routes,notices,macro=s
    try:
        before=data["turns"][-1]["packet"]
        assert sim.player_steps_completed==before["revision"]
        assert sim.ledger.clock_minutes==before["minute"]
        assert resources.ledger.stock("body:player","food")==4
        sim.play(max_steps=before["revision"]+1,verbose=False)
        assert not actions and sim.player_steps_completed==before["revision"]+1
        assert routes.last_rejection is None
        log=sim.ledger.get_narrative_log()
        assert [e["text"] for e in log if e["kind"]=="player_action"][-1]=="Look at the ferry gate."
        assert INVALID not in str(log) and REJECTED not in str(log)
        macro.sync()
        final=capture(sim,resources=resources,routes=routes,notices=notices,
                      macro=macro,scope="synthetic")
        assert final["packet"]["minute"]>before["minute"]
        return {"paired_sha256":pair["sha256"],"previous_revision":before["revision"],
                "revision":sim.player_steps_completed,"minute":final["packet"]["minute"]}
    finally:
        close(s)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input",required=True)
    parser.add_argument("--receipt")
    args=parser.parse_args()
    pair=json.loads(Path(args.input).read_text(encoding="utf-8"))
    with contextlib.redirect_stdout(io.StringIO()):
        receipt=verify(pair)
    if args.receipt:
        Path(args.receipt).write_text(json.dumps(receipt,allow_nan=False),encoding="utf-8")
    print("Cumulative Talemate paired save restored in fresh Concordia, next human turn completed.")

if __name__=="__main__":
    main()
