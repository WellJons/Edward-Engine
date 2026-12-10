"""Native Talemate renderer in its own Python environment (synthetic only).

Input is the reviewed viewer-visible turn, never the full world or private
NPC memory. No game loop, persistent memory, remote client or real
scene configuration. The result remains a draft.
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
from pathlib import Path
import sys
import tempfile
from core.turns import digest
from integrations.adventure_talemate_scene import checked_turn,draft_turn
from integrations.concordia_local import local_endpoint,_tag
from integrations.adventure_narrative_context import checked_context,populate_history


async def render_isolated(turn,*,client,workspace,context=None,embedding_function=None):
    from talemate import instance
    from talemate.tale_mate import Scene,Player
    from talemate.character import Character
    from talemate.context import ActiveScene
    from talemate.prompts.base import PrependTemplateDirectories
    import talemate.prompts.base as prompt_base
    from talemate.agents.narrator import NarratorAgent
    from talemate.agents.editor import EditorAgent
    from talemate.agents.conversation import ConversationAgent
    from talemate.agents.summarize import SummarizeAgent
    p=checked_turn(turn)
    prior=[]
    if context is not None:
        packet=checked_context(context)
        if packet["turn"]!=turn:
            raise ValueError("Narrative history belongs to another turn")
        prior=packet["prior"]
    from talemate.knowledge.context import project_character_history
    history_scene=None
    recalled=[]
    used_recall={}
    current_prefix=[]
    def set_current_prefix(entries):
        current_prefix[:]=[e["text"] for e in entries]
    # The upstream context_history delegates to a summarizer, and the
    # narrator has a RAG mixin. There is deliberately no other source in
    # this worker. Disable these paths rather than mock a private database.
    class ViewerScene(Scene):
        @classmethod
        def scenes_dir(cls):
            return str(workspace)
        def context_history(self,budget=8192,**kwargs):
            if budget<=0:
                return []
            from talemate.util import count_tokens
            # Reserve room for earlier approved events in the same scene.
            prefix=[]
            for line in reversed(current_prefix):
                proposal=["Earlier in this same scene (already happened):",line,*prefix]
                if count_tokens(proposal)>min(768,budget//3):
                    break
                prefix.insert(0,line)
            if prefix:
                prefix.insert(0,"Earlier in this same scene (already happened):")
                budget-=count_tokens(prefix)
            if history_scene is None or budget<=0:
                return prefix
            # Native token accounting and audience-aware selection. Keep the
            # current passage room available; never query unrelated memory.
            from talemate.util import count_tokens
            entries=[]
            recent=project_character_history(history_scene,p['viewer'],
                    budget=min(budget,4096),entries=entries)
            recent_ids={str(e["id"]) for e in entries if e["type"]=="dialogue"}
            # First reserve space for recent scene continuity, then use a
            # bounded prefix of relevant older episodes. Do not lose all
            # matches merely because one later item does not fit.
            recall_lines=[]
            selected=[]
            for item in recalled:
                if str(item["message_id"]) in recent_ids:
                    continue
                lines=(recall_lines or ["Earlier witnessed events (past, not new actions):"])+[item["text"]]
                if count_tokens(lines)>min(768,budget//3):
                    continue
                recall_lines=lines
                selected.append(item)
            if recall_lines:
                recent=project_character_history(history_scene,p['viewer'],
                    budget=min(budget-count_tokens(recall_lines),4096))
                for item in selected:
                    used_recall[item["entry_id"]]={"entry_id":item["entry_id"],
                                                   "source_hash":item["source_hash"]}
            return recall_lines+recent+prefix
    class ViewerNarrator(NarratorAgent):
        async def rag_build(self,*args,**kwargs):
            return []
    scene=ViewerScene()
    scene.name="Diagnostic viewer"
    scene.project_name="diagnostic_viewer"
    scene.description="Grounded fantasy. Only the supplied reviewed observations are available."
    scene.context=scene.description
    scene.perspectives.default="Second person limited to sensory observations. Do not choose for the player."
    scene.intent_state.phase=None
    scene._agent_settings_opted_out=True
    character=Character(name=p["viewer"],is_player=True)
    actor=Player(character=character,agent=None)
    actor.scene=scene
    scene.actors.append(actor)
    scene.character_data[character.name]=character
    scene.active_characters.append(character.name)
    if prior:
        history_scene=ViewerScene()
        history_scene.project_name="diagnostic_history"
        history_scene.knowledge_eligibility="perception"
        history_scene.character_data={p["viewer"]:Character(name=p["viewer"],is_player=True)}
        history_scene._agent_settings_opted_out=True
        populate_history(history_scene,prior)
    narrator=ViewerNarrator(client=client)
    narrator.scene=scene
    narrator.actions["generation_override"].config["instructions"].value=(
        "Write natural Russian as an immediate lived scene, not a retrospective summary. "
        "Use only the current viewpoint and approved sensory facts. Preserve exact meaning, "
        "order, identity, individual voice and established dialogue. Let concrete gestures, "
        "silences, interrupted speech and consequences carry emotions when supported. "
        "Do not flatten a major event into a routine briefing, invent a reaction to increase drama, "
        "make everyone agree, invent knowledge, add a new decision for the protagonist, "
        "Show unfamiliar characters through what the protagonist can see and hear, never a hidden dossier. "
        "Use grounded stakes, uncertain outcomes and concrete sensory consequences for serious danger; "
        "do not tell the player what to feel or create injuries, victory or defeat for effect. "
        "or resolve an unresolved threat. Earlier events are context, not events to repeat. "
        "Do not add an artificial question or game menu at the end.")
    editor=EditorAgent(client=client)
    editor.scene=scene
    editor.actions["fix_exposition"].enabled=False
    conversation=ConversationAgent(client=client)
    conversation.scene=scene
    summarizer=SummarizeAgent(client=None)
    summarizer.scene=scene
    previous=instance.AGENTS.copy()
    try:
        # Worker is single-use, no other active scene or generation.
        instance.AGENTS.clear()
        instance.AGENTS.update(narrator=narrator,editor=editor,conversation=conversation,summarizer=summarizer)
        if history_scene is not None and embedding_function is not None:
            from integrations.adventure_narrative_recall import recall
            recalled=await recall(history_scene,turn,workspace=workspace,embedding_function=embedding_function)
        builtins=Path(prompt_base.__file__).parent/"templates"
        with ActiveScene(scene), PrependTemplateDirectories([str(builtins/"narrator"),str(builtins/"common")]):
            result=await draft_turn(turn,narrator=narrator,isolated_scene=scene,scope="synthetic",on_source=set_current_prefix)
        if scene.history or scene.archived_history or scene.filename:
            raise RuntimeError("Renderer attempted to persist or advance scene")
        if context is not None:
            result['history_hash']=digest(prior)
            if embedding_function is not None:
                result['recalled_sources']=[used_recall[i] for i in sorted(used_recall)]
        return result
    finally:
        instance.AGENTS.clear()
        instance.AGENTS.update(previous)


async def render_local(turn,*,model,max_context=8192,context=None,embedding_model=None,embedding_function=None):
    from talemate.config import state
    from talemate.config.schema import Config
    from talemate.client.ollama import OllamaClient,ClientConfig
    if type(max_context) is not int or not 2048<=max_context<=32768:
        raise ValueError("Invalid local diagnostic context size")
    if embedding_model is not None:
        if embedding_function is not None:
            raise ValueError('Choose one embedding backend')
        from integrations.adventure_narrative_recall import local_embedding
        embedding_function=local_embedding(embedding_model)
    model=_tag(model)
    endpoint=local_endpoint()
    name="edward-diagnostic-narrator"
    # Never load the user's actual config or existing scenes. Use original
    # client settings and generation implementation, with a transient config.
    with tempfile.TemporaryDirectory(prefix="edward-narrator-") as directory:
        old_config,old_file=state.CONFIG,state.CONFIG_FILE
        state.CONFIG_FILE=Path(directory)/"config.yaml"
        state.CONFIG=Config()
        try:
            state.CONFIG.prompts.group_priority=["default"]
            state.CONFIG.prompts.template_sources={}
            state.CONFIG.clients[name]=ClientConfig(type="ollama",name=name,
                model=model,api_url=endpoint,enabled=True,
                max_token_length=max_context,api_handles_prompt_template=True,
                retry_empty_response=0,retry_rate_limit=0)
            client=OllamaClient(name=name)
            return await render_isolated(turn,client=client,workspace=Path(directory),context=context,embedding_function=embedding_function)
        finally:
            state.CONFIG,state.CONFIG_FILE=old_config,old_file


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model",required=True)
    parser.add_argument("--embedding-model",help="Installed local Ollama embedding for optional semantic recall")
    parser.add_argument("--input",required=True,help="Reviewed turn JSON only")
    parser.add_argument("--out",required=True)
    parser.add_argument("--max-context",type=int,default=8192)
    parser.add_argument("--timeout",type=int,default=180)
    args=parser.parse_args()
    if not 1<=args.timeout<=1800:
        parser.error("Invalid timeout")
    incoming=json.loads(Path(args.input).read_text(encoding="utf-8"))
    context=incoming if "prior" in incoming.get("packet",{}) else None
    turn=checked_context(context)["turn"] if context is not None else incoming
    checked_turn(turn)
    with contextlib.redirect_stdout(sys.stderr):
        result=asyncio.run(asyncio.wait_for(render_local(turn,model=args.model,
            max_context=args.max_context,context=context,embedding_model=args.embedding_model),timeout=args.timeout))
    path=Path(args.out)
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("x",encoding="utf-8") as file:
        json.dump(result,file,ensure_ascii=False,allow_nan=False)
    print(json.dumps({"status":"needs_review","draft_hash":digest(result)},ensure_ascii=False))


if __name__=="__main__":
    main()
