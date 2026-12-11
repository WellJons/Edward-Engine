"""CI ONLY: emulate Astra's outbox using unchanged approved native source.

This is NOT Astra, NOT narrative generation and NOT semantic approval.
It qualifies the real on-disk AstraClient/EdwardChronicles protocol without
depending on a connected local desktop, paying tokens or sending secrets.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from core import native_session_store as store


def simulate(bridge):
    bridge=Path(bridge)
    inbox=bridge/"inbox"
    outbox=bridge/"outbox"
    if not inbox.is_dir():
        raise ValueError("Astra bridge request queue is missing")
    outbox.mkdir(parents=True,exist_ok=True)
    created=[]
    for req in sorted(inbox.glob("as-scene-*.json")):
        if req.is_symlink() or req.stat().st_size>512000:
            raise ValueError("Invalid fixture Astra request")
        data=json.loads(req.read_text(encoding="utf-8"))
        if set(data)!={"id","prompt"} or data["id"]!=req.stem:
            raise ValueError("Unbound Astra request")
        prompt=data["prompt"]
        if not isinstance(prompt,str) or not prompt.strip():
            raise ValueError("Empty Astra fixture input")
        view=json.loads(prompt.rsplit("\n",1)[-1])
        required={"scope","pair_sha256","turn_hash","revision","viewer",
                  "minute","player_action","consequences","recent_history",
                  "earlier_witnessed_encounters","dramatic_direction"}
        if (not isinstance(view,dict)
            or not required<=set(view) or set(view)-required-{"style_feedback"}
            or view["scope"]!="synthetic"
            or not isinstance(view["consequences"],list)
            or not view["consequences"]):
            raise ValueError("Astra fixture received unexpected private world content")
        if "style_feedback" in view:
            from providers.astra.style_feedback import validated_profile
            validated_profile(view["style_feedback"])
        for secret in ("native_scene","world_facts","npc_private","faction_secret",
                       "private_goals","hidden_dossier"):
            if secret in prompt:
                raise ValueError("Astra fixture received a prohibited private field")
        answer={"turn_hash":view["turn_hash"],
                "blocks":[{"id":e["id"],"text":e["text"]}
                          for e in view["consequences"]]}
        result={"id":data["id"],"status":"success",
                "text":json.dumps(answer,sort_keys=True,ensure_ascii=False),
                "elapsed_seconds":0}
        store._atomic_json(outbox/req.name,result,immutable=True)
        created.append(data["id"])
    if len(created)!=1:
        raise ValueError("Expected exactly one synthetic Astra narration request")
    return {"scope":"synthetic","status":"fixture_transport_only",
            "source_response_emitted":True,"model_called":False,
            "narrative_reviewed":False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bridge",required=True)
    args=parser.parse_args()
    print(json.dumps(simulate(args.bridge),sort_keys=True))


if __name__=="__main__":
    main()
