"""Conservative automatic publication of already reviewed synthetic sources.

This is not a semantic reviewer or a canonical director. It cannot approve
a new world, paraphrases, or any unseen player decision. The exact-source
route can finish an already approved world without a second human review.
"""
from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from core.turns import digest
from integrations.adventure_talemate_scene import action_text
from local_web.jobs import Jobs
from local_web.store import Store,Conflict


class SemanticReviewRequired(ValueError):
    """The source and prose differ; leave the job intact for trusted review."""


def source_receipt(row,base,*,story_play=False):
    """Bind the draft to its approved world and exact previous visible history."""
    from integrations.adventure_narrative_context import export_context,checked_context
    from integrations.adventure_talemate_scene import review_draft
    from local_web.fast_play import EVIDENCE
    if row["stage"]!="narrative_review":
        raise Conflict("Expected exact pending narrative review")
    context=checked_context(export_context(row["candidate"],row["approval"],base=base))
    turn=context["turn"];p=turn["packet"]
    expected={"scope":"synthetic","run_id":p["run_id"],"revision":p["revision"],
        "context_hash":turn["hash"],"player_action":action_text(p),
        "history_hash":digest(context["prior"]),
        "blocks":[{"id":e["id"],"kind":e["kind"],"text":e["text"],
                   "verbatim":e["kind"]=="npc_resolution"} for e in p["consequences"]],
        "status":"needs_review","world_changed":False,"history_committed":False}
    draft=row["draft"]
    if draft!=expected or digest(draft)!=digest(expected):
        if not (story_play and (row.get("policy") or {}).get("astra_story_play") is True
                and row["approval"]["packet"]["evidence"]==EVIDENCE):
            raise SemanticReviewRequired("Only exact approved source text can be automatically published")
        # Explicit synthetic story mode: accept a structurally bound prose
        # pass, not an independent semantic attestation. NPC blocks stay exact.
        if not isinstance(draft,dict) or {k:v for k,v in draft.items() if k!="blocks"}!={k:v for k,v in expected.items() if k!="blocks"}:
            raise SemanticReviewRequired("Story prose changed source envelope")
        try:
            return review_draft(turn,draft,reviewed_hash=digest(draft),
                evidence="Synthetic story play: Astra presentation, source identity and verbatim NPC validation only; no independent semantic review",scope="synthetic")
        except (ValueError,TypeError,KeyError) as exc:
            raise SemanticReviewRequired("Story prose failed native source validation") from exc
    return review_draft(turn,draft,reviewed_hash=digest(draft),
        evidence=("Synthetic fast play: exact source, no semantic review" if row["approval"]["packet"]["evidence"]==EVIDENCE else "Automatic exact-source comparison; prior trusted world review; no semantic model approval"),
        scope="synthetic")


def apply_prequalified_world(store,request,*,candidate,approval):
    """Apply an EXTERNALLY reviewed exact candidate receipt, never self-approve.

    Useful for replay/qualification. The existing approval contract validates
    the current base and every selected source. No trust is inferred from
    hashes alone; the caller must be the trusted local reviewer.
    """
    jobs=Jobs(store);row=jobs.current()
    if not row or row["request_id"]!=request or row["stage"]!="world_review":
        raise Conflict("No exact world review pending")
    if row["candidate"]!=candidate or digest(row["candidate"])!=digest(candidate):
        raise Conflict("Prequalified candidate differs from the pending world")
    jobs.approve(request,approval)


def fixture_reference(turn):
    """Minimal synthetic projection; never infer places, traits or chronology."""
    p=turn["packet"]
    return {"schema":1,"scope":"fixture","revision":p["revision"],
        "source":"Exact-source synthetic publication","reviewer":"exact-source gate",
        "scene":{"title":"Diagnostic rehearsal","date":None,"place":None,
                 "description":None,"mood":"neutral","present":[]},
        "hero":{"name":p["viewer"],"condition":None,"inventory":None,"abilities":None},
        "people":[],"places":[],"routes":[],"chronology":[]}


async def publish_exact(store,request,*,scene_factory,story_play=False):
    """Use original Talemate archive/restore and existing atomic publication.

    A fresh scene is disposable. If a browser cancels, another reviewer
    publishes, or the base changes during archive construction, Store rejects
    the stale result. No intermediate state becomes visible.
    """
    from integrations.adventure_turn_review import archive_candidate
    from integrations.adventure_talemate_checkpoint import restore_native_session,restore_source_archive,next_segment
    from local_web.fast_play import EVIDENCE
    from talemate.character import Character
    jobs=Jobs(store);row=jobs.current()
    if not row or row["request_id"]!=request:
        raise Conflict("No exact pending request")
    base=store.native_base()
    receipt=source_receipt(row,base,story_play=story_play)
    turn=row["approval"]["packet"]["turn"]
    scene=scene_factory()
    viewer=turn["packet"]["viewer"]
    _,rollover=next_segment(base)
    if base is None or rollover:
        scene.knowledge_eligibility="perception"
        scene.name="Exact-source web rehearsal"
        scene.project_name="exact_source_web_rehearsal"
        scene.character_data={viewer:Character(name=viewer,is_player=True)}
    elif row["approval"]["packet"]["evidence"]==EVIDENCE:
        restore_source_archive(base,scene=scene,scope="synthetic")
    else:
        await restore_native_session(base,scene=scene,scope="synthetic")
    pair=archive_candidate(scene,row["candidate"],row["approval"],base=base,scope="synthetic")
    reference=fixture_reference(turn)
    if story_play:
        from local_web.story_routes import scene_reference
        reference=scene_reference(pair,turn,reference,version=2)
    bundle={"candidate":row["candidate"],"approval":row["approval"],"pair":pair,
        "narrative":receipt,"reference":reference}
    return store.native_publish(request,bundle)


async def advance(store,*,scene_factory,fast_play=False):
    row=Jobs(store).current()
    if not row:return "idle"
    if fast_play:
        from local_web.fast_play import eligible,approve_pending,EVIDENCE
        try:
            if row["stage"]=="world_review":
                # approve_pending already checks eligibility before approving.
                approve_pending(store,row)
                return "approved"
            eligible(store)
            if row["stage"]=="narrative_review" and row["approval"]["packet"]["evidence"]!=EVIDENCE:
                return "manual_review_required"
        except (Conflict,ValueError):
            return "fast_play_blocked"
    if row["stage"]!="narrative_review":return row["stage"] or "queued"
    previous=store.native_previous()
    if store.quality_required() or (previous and "quality" in previous):
        return "quality_review_required"
    try:
        await publish_exact(store,row["request_id"],scene_factory=scene_factory,story_play=fast_play and (row.get("policy") or {}).get("astra_story_play") is True)
    except SemanticReviewRequired:return "semantic_review_required"
    except Conflict:return "changed"
    return "published"


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data",type=Path,required=True)
    parser.add_argument("--once",action="store_true")
    parser.add_argument("--astra-fast-play",action="store_true",help="Opt-in synthetic foreground source, no semantic review")
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    if args.data.resolve().is_relative_to(root):parser.error("Keep private data outside checkout")
    if not (args.data/"chat.sqlite3").is_file():parser.error("Existing rehearsal database required")
    from talemate.tale_mate import Scene
    from local_web.server import process_lock
    with process_lock(args.data/"native-review.lock"):
        store=Store(args.data/"chat.sqlite3")
        if store.native_status()["mode"]!="native_rehearsal":parser.error("Synthetic native rehearsal required")
        async def loop():
            last=None
            while True:
                status=await advance(store,scene_factory=Scene,fast_play=args.astra_fast_play)
                if status!=last:print(status,flush=True);last=status
                if args.once:return
                await asyncio.sleep(1)
        try:asyncio.run(loop())
        except KeyboardInterrupt:pass


if __name__=="__main__":
    main()
