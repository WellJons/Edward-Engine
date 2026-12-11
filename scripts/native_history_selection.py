"""Single-use pinned Talemate history-selection worker (no narrator calls)."""
import argparse
import asyncio
import contextlib
import json
import os
from pathlib import Path
import tempfile
from integrations.adventure_history_selection import select
from integrations.adventure_narrative_context import checked_context

async def run(context,*,embedding_model=None,summaries=None):
    from talemate.tale_mate import Scene
    from talemate.config import state
    from talemate.config.schema import Config
    with tempfile.TemporaryDirectory(prefix="edward-history-") as directory:
        workspace=Path(directory)
        old_config,old_file=state.CONFIG,state.CONFIG_FILE
        state.CONFIG_FILE=workspace/"config.yaml";state.CONFIG=Config()
        try:
            class HistoryScene(Scene):
                @classmethod
                def scenes_dir(cls):return str(workspace)
                @property
                def conversation_format(self):
                    # Detached history selection has no summarizer agent.
                    # Use the original native chat-format projection (as
                    # native audience_documents does) rather than loading
                    # an unrelated model/client just for its format setting.
                    return "chat"
            scene=HistoryScene()
            scene.project_name="diagnostic_history"
            embedding=None
            if embedding_model:
                from integrations.adventure_narrative_recall import local_embedding
                embedding=local_embedding(embedding_model)
            return await select(context,scene=scene,workspace=workspace,embedding_function=embedding,summaries=summaries)
        finally:
            state.CONFIG,state.CONFIG_FILE=old_config,old_file

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input",required=True,type=Path)
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--embedding-model")
    parser.add_argument("--summaries",type=Path)
    a=parser.parse_args()
    if a.input.stat().st_size>64*1024*1024:parser.error("History input too large")
    context=json.loads(a.input.read_text(encoding="utf-8-sig"))
    checked_context(context)
    summaries=None
    if a.summaries is not None:
        if a.summaries.stat().st_size>1024*1024:parser.error("Summary catalog too large")
        summaries=json.loads(a.summaries.read_text(encoding="utf-8-sig"))
        from integrations.adventure_reviewed_summaries import validate
        validate(context,summaries)
    with open(os.devnull,"w",encoding="utf-8") as quiet,contextlib.redirect_stdout(quiet):
        receipt=asyncio.run(run(context,embedding_model=a.embedding_model,summaries=summaries))
    fd=os.open(a.out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w",encoding="utf-8") as file:
        json.dump(receipt,file,ensure_ascii=False,allow_nan=False)
if __name__=="__main__":main()
