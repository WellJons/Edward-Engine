"""Run a native local-model round in the Concordia virtual environment.

JSON input: list of synthetic, hash-bound Edward actor contexts on stdin.
No database access. Output only validated intentions.
"""
from __future__ import annotations

import argparse
from contextlib import redirect_stdout
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from integrations.concordia_batch import run_round
from integrations.concordia_local import factories


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dialogue", action="store_true")
    parser.add_argument("--model", required=True)
    parser.add_argument("--embedding-model", required=True)
    args = parser.parse_args()
    raw = sys.stdin.read(1000001)
    if len(raw) > 1000000:
        raise SystemExit("Synthetic round exceeds input limit")
    contexts = json.loads(raw)
    model_factory, embedder_factory = factories(args.model, args.embedding_model)
    # Protect the JSON response channel from upstream diagnostic printing.
    with redirect_stdout(sys.stderr):
        if args.dialogue:
            from integrations.concordia_dialogue import checked_context, propose_dialogue
            data = checked_context(contexts)
            actor = data["actor"]
            result = propose_dialogue(contexts, model=model_factory(actor),
                                      embedder=embedder_factory(actor), scope="synthetic")
        else:
            result = run_round(contexts, model_factory=model_factory,
                               embedder_factory=embedder_factory, scope="synthetic")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
