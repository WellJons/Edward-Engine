"""Verify independent world continuation after a cumulative native Talemate save."""
import argparse
import contextlib
import io
import json
from unittest.mock import patch
from pathlib import Path
from integrations.adventure_talemate_checkpoint import validate_session
from scripts.native_session_rehearsal import REJECTED,INVALID
from scripts.native_turn import propose
from integrations.adventure_turn_review import validate_candidate,ledger

def verify(pair):
    data=validate_session(pair)
    before=data["turns"][-1]["packet"]
    original=json.dumps(pair,sort_keys=True,allow_nan=False)
    # A fixture checkpoint cannot be restored under a different model's
    # embeddings. Rejection must occur before constructing any LLM client.
    profile={"mode":"local_ollama","endpoint":"http://127.0.0.1:11434",
             "model":"diagnostic:latest","model_digest":"a"*64,
             "embedding_model":"diagnostic-embed:latest","embedding_digest":"b"*64}
    with patch("integrations.concordia_local.installed_profile",return_value=profile), \
         patch("integrations.concordia_local.factories") as build:
        try:
            propose("Look at the ferry gate.",base=pair,model_name=profile["model"],
                    embedding_model=profile["embedding_model"])
        except ValueError as exc:
            assert "artifacts differ" in str(exc)
        else:
            raise AssertionError("Mismatched model was accepted")
        build.assert_not_called()
    candidate=propose("Look at the ferry gate.",base=pair)
    p=validate_candidate(candidate,pair)
    w,log=ledger(p["world"])
    assert p["revision"]==before["revision"]+1
    assert w["minute"]>before["minute"]
    assert w["resources"]["resources"]["ledger"]["stocks"]["body:player"]["food"]==4
    assert [e["text"] for e in log if e["kind"]=="player_action"][-1]=="Look at the ferry gate."
    assert INVALID not in str(log) and REJECTED not in str(log)
    assert json.dumps(pair,sort_keys=True,allow_nan=False)==original
    return {"paired_sha256":pair["sha256"],"previous_revision":before["revision"],
            "revision":p["revision"],"minute":w["minute"]}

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
