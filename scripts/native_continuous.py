"""One resuming synthetic native turn entry point: Adventure -> Talemate -> save.

This is a usable diagnostic command, NOT yet the canonical Chronicles service.
It deliberately reuses original Adventure player input and native Talemate
Scene, plus existing director review; it does not create another game engine.

Commands:
  status --root DIR
  propose --root DIR --request IDENT --action "..."
  approve --root DIR --request IDENT --entry ID:SHA --evidence "..." --talemate-python PY
  turn --root DIR --request IDENT --action "..." --fixture-review --talemate-python PY
  verify --root DIR

The fixture-review shortcut is only for the fixed, noncanonical fixture
model. Real NPC/real model results need independent director approval.
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import subprocess
import sys

from core.turns import digest
from core import native_session_store as store

ROOT=Path(__file__).resolve().parents[1]
DEFAULT_ROOT=ROOT/"external-runtime"/"native-continuous"


def _first_mismatch(a,b,path="$"):
    """Return only the first changed key/index, never private content."""
    if type(a) is not type(b):
        # Original TopicBus and JSON save/restore can represent the same
        # exact timestamp as 1 or 1.0. Python dict equality already
        # accepts that equality; report only an ACTUAL state difference.
        if type(a) in (int,float) and type(b) in (int,float) and a==b:
            return None
        return path+"<type>"
    if isinstance(a,dict):
        if set(a)!=set(b):
            missing=sorted(set(a)^set(b))
            return path+"."+str(missing[0])+"<key>"
        for key in sorted(a):
            mismatched=_first_mismatch(a[key],b[key],path+"."+str(key))
            if mismatched:
                return mismatched
        return None
    if isinstance(a,list):
        if len(a)!=len(b):
            return path+"<length>"
        for i,(x,y) in enumerate(zip(a,b)):
            mismatch=_first_mismatch(x,y,path+f"[{i}]")
            if mismatch:
                return mismatch
        return None
    return path if a!=b else None


def _native_restorable_data(native, *, check_rebuilt_hashes=False):
    """Keep ALL native world/agent memory, excluding known derived indices.

    Upstream Generic.restore ignores UI-only component_info and the
    inspection counter. Pinned BasicAssociativeMemory.set_state explicitly
    REBUILDS stored_hashes from restored text using Python hash(), whose seed
    differs across processes. The authoritative memory text and embeddings
    are compared in full. On the freshly restored side, check that its
    derived duplicate index agrees with the actual retained text.
    """
    clone=copy.deepcopy(native)
    if not isinstance(clone,dict):
        raise ValueError("Invalid original Adventure native checkpoint")
    clone.pop("checkpoint_counter",None)
    for section in ("entities","game_masters"):
        members=clone.get(section)
        if not isinstance(members,dict):
            raise ValueError("Original native actor registry is unavailable")
        for value in members.values():
            if not isinstance(value,dict):
                raise ValueError("Invalid original native actor checkpoint")
            value.pop("component_info",None)
    if check_rebuilt_hashes:
        # Only an INSTANTIATED native entity has necessarily run
        # BasicAssociativeMemory.set_state in this process. Hibernated
        # RosterManager.live_entity_states store the original raw payload
        # without rehydrating their memory banks, so their hash cache may
        # legitimately come from a different Python process.
        for value in clone["entities"].values():
            direct=value.get("components",{}).get("context_components",{}).get("__memory__")
            if not isinstance(direct,dict):
                continue
            bank=direct.get("memory_bank")
            if not isinstance(bank,dict) or "stored_hashes" not in bank:
                continue
            try:
                texts=json.loads(bank["memory_bank"])["text"]
                if not isinstance(texts,dict):
                    raise ValueError("Invalid live native text column")
                expected={hash((text,)) for text in texts.values()}
            except (TypeError,KeyError,ValueError) as exc:
                raise ValueError("Malformed live native associative memory") from exc
            if set(bank["stored_hashes"])!=expected:
                raise ValueError("Live native memory duplicate index disagrees with text")
    def visit(node):
        if isinstance(node,dict):
            # Also normalize archived or hibernated WARM NPC live entity
            # checkpoints nested inside the original RosterManager.
            if isinstance(node.get("__memory__"),dict):
                bank=node["__memory__"].get("memory_bank")
                if isinstance(bank,dict) and "stored_hashes" in bank:
                    hashes=bank["stored_hashes"]
                    raw=bank.get("memory_bank")
                    if (not isinstance(hashes,list)
                        or any(type(h) is not int for h in hashes)
                        or not isinstance(raw,str)):
                        raise ValueError("Invalid upstream memory duplicate index")
                    # Both live and hibernated native memories share
                    # the same authoritative serialized text and embeddings.
                    # Only their derived per-process hash cache is removed.
                    del bank["stored_hashes"]
            for val in node.values():
                visit(val)
        elif isinstance(node,list):
            for val in node:
                visit(val)
    visit(clone)
    return clone


def _same_native_checkpoint(actual, sealed):
    """Compare full native restorable state, excluding only documented UI metadata.

    scripts.native_turn.propose intentionally seals diagnostic_model_profile
    and diagnostic_model_mode *around* a real original Adventure checkpoint.
    Concordia's own snapshot does not contain these two host metadata keys.
    Remove only those host markers and the native snapshot counter / UI-only
    component_info; require equality of every original restorable component.
    """
    from integrations.adventure_checkpoint import _digest
    canonical=copy.deepcopy(sealed)
    if not isinstance(canonical,dict) or not isinstance(canonical.get("packet"),dict):
        raise ValueError("Invalid source-bound native world checkpoint")
    canonical["packet"].pop("diagnostic_model_mode",None)
    canonical["packet"].pop("diagnostic_model_profile",None)
    from integrations.adventure_macro import compare_saved_macro
    expected_macro=canonical["packet"].get("macro")
    actual_macro=actual.get("packet",{}).get("macro")
    if not isinstance(expected_macro,dict) or not isinstance(actual_macro,dict):
        return False
    if compare_saved_macro(expected_macro,actual_macro) is not None:
        return False
    # Deep Time's own checkpoint counter and UI component_info change
    # during serialization and are deliberately ignored by its *existing*
    # fully stateful comparator. Every other original world field remains
    # byte-for-byte identical; never suppress a changed economic/world fact.
    canonical["packet"]["macro"]=copy.deepcopy(actual_macro)
    expected_native=canonical["packet"].get("native_adventure")
    actual_native=actual.get("packet",{}).get("native_adventure")
    if _native_restorable_data(expected_native)!=_native_restorable_data(
            actual_native,check_rebuilt_hashes=True):
        return False
    # Compare original restorable actor and world components *first*, then
    # normalize only upstream's UI-only inspection values for envelope equality.
    canonical["packet"]["native_adventure"]=copy.deepcopy(actual_native)
    # Each original envelope must authenticate its own EXACT bytes. The
    # native TopicBus normalizes a retained timestamp from int to float on
    # JSON restore; 11 and 11.0 represent the same original clock reading,
    # but produce different SHA strings. Compare semantically equivalent
    # original packets only AFTER independently verifying both real hashes.
    return (actual.get("sha256")==_digest(actual["packet"])
            and sealed.get("sha256")==_digest(sealed["packet"])
            and actual["packet"]==canonical["packet"])


def _pending(root,req):
    p=store.read_pending(root,req,"candidate")
    if p is None:
        raise ValueError("No matching pending native turn; propose it first")
    if (not isinstance(p,dict) or set(p)!={"base_commit","action_hash","candidate"}
        or not isinstance(p["candidate"],dict) or
        p["candidate"].get("sha256")!=digest(p["candidate"].get("packet"))):
        raise ValueError("Invalid pending native candidate")
    return p


def _output_current(root,*,include_source=False):
    head=store.current(root)
    if head is None:
        return {"scope":"synthetic","status":"new","revision":0,"commit":None,
                "actor":"Diagnostic traveler","publication_allowed":False}
    turns=head["pair"]["packet"]["turns"]
    latest=turns[-1]["packet"]
    result={"scope":"synthetic","status":"saved","revision":len(turns),
            "commit":head["commit"],"world_sha256":head["pair"]["packet"]["world"]["sha256"],
            "minute":latest["minute"],"actor":latest["viewer"],
            "request":head["record"]["request_id"],
            "publication_allowed":False}
    if include_source:
        result["history"]=[{"revision":t["packet"]["revision"],
                            "action":t["packet"]["action"]["text"],
                            "source":[{"kind":e["kind"],"text":e["text"]}
                                      for e in t["packet"]["consequences"]]}
                           for t in turns]
    return result


def propose(root,req,action):
    """Run exactly one original native player turn on an uncommitted fork."""
    from integrations.adventure_turn_review import validate_candidate
    from scripts.native_turn import propose as native_propose
    req=store.request_id(req)
    if not isinstance(action,str) or not action.strip() or len(action)>16000:
        raise ValueError("An exact explicit player action is required")
    with store.locked(root) as directory:
        old=store.lookup(directory,req)
        if old is not None:
            if old["record"]["action_hash"]!=digest(action):
                raise ValueError("Request ID reused with another player action")
            return {"status":"already_saved","request":req,"commit":old["commit"],
                    "revision":old["record"]["revision"]}
        pending=store.read_pending(directory,req,"candidate")
        if pending is None:
            # One pending player action per session; a conflicting outstanding
            # proposal cannot be silently replaced or recomputed.
            # Immutable candidate files are intentionally retained for
            # audit after a successful commit. Only an UNCOMMITTED different
            # request may block a new player turn.
            other=[p for p in (directory/"pending").glob("*.candidate.json")
                   if (p.name!=req+".candidate.json"
                       and store.lookup(directory,p.name[:-len(".candidate.json")]) is None)]
            if other:
                raise ValueError("Another native turn awaits director review")
            head=store.current(directory)
            base=head["pair"] if head else None
            before=head["commit"] if head else None
            from scripts.native_world_prelude import verified as verified_remote
            remote=verified_remote(directory,req)
            with contextlib.redirect_stdout(io.StringIO()):
                candidate=native_propose(action,base=base,
                    reviewed_remote_world=remote["world"] if remote else None)
            validate_candidate(candidate,base)
            if remote is not None:
                _check_native_prelude_extension(remote["world"],candidate,action)
            pending={"base_commit":before,"action_hash":digest(action),
                     "candidate":candidate}
            store.write_pending(directory,req,"candidate",pending)
        elif pending["action_hash"]!=digest(action):
            raise ValueError("Pending request ID already bound to another action")
        p=_pending(directory,req)
        head=store.current(directory)
        if (head["commit"] if head else None)!=p["base_commit"]:
            raise ValueError("Pending candidate is no longer based on the saved HEAD")
        cp=validate_candidate(p["candidate"],head["pair"] if head else None)
        from scripts.native_world_prelude import verified as verified_remote
        remote=verified_remote(directory,req)
        if remote is not None:
            _check_native_prelude_extension(remote["world"],p["candidate"],action)
        return {"status":"needs_director_review","scope":"synthetic",
                "request":req,"base_commit":p["base_commit"],
                "candidate_sha256":p["candidate"]["sha256"],
                "world_sha256":cp["world"]["sha256"],"revision":cp["revision"],
                "entries":[{"id":e["entry"]["id"],"kind":e["entry"]["kind"],
                            "hash":e["hash"]} for e in cp["entries"]],
                "publication_allowed":False}


def _check_native_prelude_extension(remote_world,candidate,action):
    """Prove the human proposal EXTENDS reviewed autonomous original journal.

    Exact remote actor causality is checked before any scene archive. Ed's
    authored action must occur AFTER the entire remote step, never inside it.
    """
    from integrations.adventure_talemate_checkpoint import (
        native_journal,match_journal_extension)
    old,old_log=native_journal(remote_world)
    new,new_log=native_journal(candidate["packet"]["world"])
    added=match_journal_extension(old_log,new_log)
    human=[e for e in added if e["kind"]=="player_action"]
    if (len(human)!=1 or human[0]["text"]!=action
        or human[0]["actor"]!=old["player"]
        or new["minute"]<old["minute"]):
        raise ValueError("Human turn did not extend the exact reviewed autonomous world")
    return True


def world_discover(root):
    from scripts.native_world_prelude import discover
    return discover(root)


def world_stage(root,req,choice,reviewer):
    from scripts.native_world_prelude import stage
    return stage(root,req,choice,reviewer=reviewer)


def world_review(root,req,world_hash,evidence):
    from scripts.native_world_prelude import review
    return review(root,req,world_hash=world_hash,evidence=evidence)


def world_inspect(root,req):
    from scripts.native_world_prelude import inspect
    return inspect(root,req)


def world_reject(root,req,evidence):
    from scripts.native_world_prelude import reject
    return reject(root,req,evidence=evidence)


def _review_choice(p,*,items,evidence,fixture_review=False):
    """Explicit source IDs or an intentionally limited, documented fixture gate."""
    from integrations.adventure_turn_review import _native_ledger,model_profile
    cp=p["candidate"]["packet"]
    if fixture_review:
        if items or evidence:
            raise ValueError("Fixture review cannot be combined with manual review")
        if model_profile(cp["world"]["packet"])!={"mode":"fixture"}:
            raise ValueError("Fixture review is forbidden for real model output")
        location=_native_ledger(cp["world"]["packet"])["player_location_id"]
        chosen={e["entry"]["id"]:e["hash"] for e in cp["entries"]
                if e["entry"]["kind"]=="scene_resolution"
                and e["entry"]["location_id"]==location}
        if len(chosen)!=1:
            raise ValueError("Fixture-only shortcut requires exactly one local scene resolution")
        evidence="DETERMINISTIC FICTIONAL FIXTURE ONLY. No independent semantic or canonical review."
        return chosen,evidence
    if not isinstance(evidence,str) or not evidence.strip() or len(evidence)>2000:
        raise ValueError("Explicit independent director review evidence required")
    if not items:
        raise ValueError("Explicit reviewed source IDs and hashes required")
    chosen={}
    for item in items:
        ident,sep,sha=item.partition(":")
        if (not sep or not ident.isdecimal() or len(sha)!=64
            or int(ident) in chosen or any(c not in "0123456789abcdef" for c in sha)):
            raise ValueError("Use unique source ID:SHA256 entries")
        chosen[int(ident)]=sha
    return chosen,evidence


def approve(root,req,*,items=(),evidence=None,fixture_review=False,talemate_python,
            timeout=600):
    """Two original runtimes finish one native source-and-scene commit.

    First a sealed director approval is written; then independently running
    Talemate stages the pair; finally Concordia restores it before HEAD
    moves. Interruption at any stage leaves previous HEAD untouched.
    """
    from integrations.adventure_turn_review import (
        approve as native_approve,validate_approval,validate_candidate)
    from integrations.adventure_checkpoint import restore
    from scripts.native_session_rehearsal import close,factory,snapshot
    req=store.request_id(req)
    if type(timeout) is not int or not 1<=timeout<=1800:
        raise ValueError("Bounded native archive worker timeout required")
    # Never resolve the venv interpreter symlink to the system Python:
    # resolving .venv/bin/python discards Talemate's site-packages.
    talemate_python=Path(talemate_python).absolute()
    if not talemate_python.is_file():
        raise FileNotFoundError("Pinned Talemate Python interpreter not installed")
    with store.locked(root) as directory:
        old=store.lookup(directory,req)
        if old is not None:
            return {"status":"already_saved","request":req,"commit":old["commit"],
                    "revision":old["record"]["revision"]}
        record=_pending(directory,req)
        head=store.current(directory)
        if (head["commit"] if head else None)!=record["base_commit"]:
            raise ValueError("Original native world advanced since proposal")
        base=head["pair"] if head else None
        candidate=record["candidate"]
        cp=validate_candidate(candidate,base)
        from scripts.native_world_prelude import verified as verified_remote
        remote=verified_remote(directory,req)
        if remote is not None:
            _check_native_prelude_extension(remote["world"],candidate,
                                            candidate["packet"]["action"])
        reviewed,evidence_text=_review_choice(record,items=items,evidence=evidence,
                                               fixture_review=fixture_review)
        decision=native_approve(candidate,base=base,world_hash=cp["world"]["sha256"],
            reviewed_hashes=reviewed,evidence=evidence_text,scope="synthetic")
        saved_approval=store.read_pending(directory,req,"approval")
        if saved_approval is not None and saved_approval!=decision:
            raise ValueError("A different independent approval was previously staged")
        if saved_approval is None:
            store.write_pending(directory,req,"approval",decision)
        validate_approval(candidate,decision,base)
        pair_path=store.pending_path(directory,req,"pair")
        if not pair_path.is_file():
            from scripts.native_session import worker_env
            command=[str(talemate_python),"-m","scripts.native_archive_worker",
                "--candidate",str(store.pending_path(directory,req,"candidate"))]
            # Worker accepts actual candidate envelope, not the metadata
            # around it; pass the separate immutable sealed candidate file.
            pure_candidate=directory/"pending"/(req+".sealed-candidate.json")
            if pure_candidate.is_file():
                if json.loads(pure_candidate.read_text(encoding="utf-8"))!=candidate:
                    raise ValueError("Changed sealed candidate awaiting Talemate")
            else:
                store._atomic_json(pure_candidate,candidate,immutable=True)
            command[-1]=str(pure_candidate)
            command.extend(["--approval",str(store.pending_path(directory,req,"approval")),
                            "--out",str(pair_path)])
            if base is not None:
                command.extend(["--base",str(directory/"pairs"/(base["sha256"]+".json"))])
            subprocess.run(command,cwd=ROOT/"vendor"/"talemate",
                env=worker_env(ROOT),check=True,timeout=timeout)
        pair=json.loads(pair_path.read_text(encoding="utf-8"))
        # True independent upstream Adventure restore must succeed before
        # this checkpoint becomes authoritative.
        restored=restore(copy.deepcopy(pair["packet"]["world"]),
                         factory=lambda:factory([]),scope="synthetic")
        try:
            actual=snapshot(restored)
            if not _same_native_checkpoint(actual,pair["packet"]["world"]):
                from integrations.adventure_checkpoint import _digest
                normalized=copy.deepcopy(pair["packet"]["world"])
                normalized["packet"].pop("diagnostic_model_mode",None)
                normalized["packet"].pop("diagnostic_model_profile",None)
                normalized["sha256"]=_digest(normalized["packet"])
                from integrations.adventure_macro import compare_saved_macro
                macro_diff=compare_saved_macro(
                    normalized["packet"]["macro"],actual["packet"]["macro"])
                if macro_diff:
                    raise ValueError("Original native macro restore differs at "+macro_diff)
                normalized["packet"]["macro"]=copy.deepcopy(actual["packet"]["macro"])
                normalized["sha256"]=_digest(normalized["packet"])
                raise ValueError("Restored original Adventure differs at "+
                                 str(_first_mismatch(actual,normalized)))
        finally:
            close(restored)
        committed=store.commit(directory,req=req,action_hash=record["action_hash"],
            approval=decision,pair=pair,base_commit=record["base_commit"])
        current=store.current(directory)
        return {"status":"saved","scope":"synthetic","request":req,
                "commit":committed,"revision":current["record"]["revision"],
                "world_sha256":pair["packet"]["world"]["sha256"],
                "pair_sha256":pair["sha256"],
                "publication_allowed":False}


def verify(root):
    """Read the real saved Adventure, restore it, then confirm paired bytes."""
    from integrations.adventure_checkpoint import restore
    from scripts.native_session_rehearsal import close,factory,snapshot
    with store.locked(root) as directory:
        state=store.current(directory)
        if state is None:
            raise ValueError("No committed native world yet")
        sim=restore(copy.deepcopy(state["pair"]["packet"]["world"]),
                    factory=lambda:factory([]),scope="synthetic")
        try:
            snapshot_value=snapshot(sim)
            same=_same_native_checkpoint(snapshot_value,
                state["pair"]["packet"]["world"])
        finally:
            close(sim)
        if not same:
            from integrations.adventure_checkpoint import _digest
            from integrations.adventure_macro import compare_saved_macro
            sealed=copy.deepcopy(state["pair"]["packet"]["world"])
            actual=snapshot_value
            macro_diff=compare_saved_macro(
                sealed["packet"]["macro"],actual["packet"]["macro"])
            if macro_diff:
                raise ValueError("Native Adventure verify macro mismatch at "+macro_diff)
            sealed["packet"].pop("diagnostic_model_mode",None)
            sealed["packet"].pop("diagnostic_model_profile",None)
            native_diff=_first_mismatch(
                _native_restorable_data(sealed["packet"]["native_adventure"]),
                _native_restorable_data(actual["packet"]["native_adventure"],
                                        check_rebuilt_hashes=True),
                "$.native_restorable")
            if native_diff:
                raise ValueError("Native Adventure restorable world differs at "+native_diff)
            if actual["sha256"]!=_digest(actual["packet"]):
                raise ValueError("Restored Adventure SHA is not authentic")
            saved=state["pair"]["packet"]["world"]
            if saved["sha256"]!=_digest(saved["packet"]):
                raise ValueError("Original Adventure SHA is not authentic")
            sealed["packet"]["native_adventure"]=copy.deepcopy(actual["packet"]["native_adventure"])
            sealed["packet"]["macro"]=copy.deepcopy(actual["packet"]["macro"])
            sealed["sha256"]=_digest(sealed["packet"])
            raise ValueError("Native Adventure verify diverged at "+
                             str(_first_mismatch(actual,sealed)))
        return {"status":"verified_restored_pair","scope":"synthetic",
                "revision":state["record"]["revision"],"commit":state["commit"],
                "publication_allowed":False}


def _astra_pair(root,req):
    """Select an ALREADY COMMITTED original source turn, including history."""
    from integrations.adventure_talemate_checkpoint import validate_session
    req=store.request_id(req)
    record=store.lookup(root,req)
    if record is None:
        raise ValueError("Astra can narrate only a committed native player turn")
    pair=store._pair(store._safe_root(root),record["record"]["pair_sha256"],
                     record["record"]["revision"])
    validate_session(pair)
    return pair


def _astra_file(root,pair,extension):
    """Astra private artifacts cannot replace authoritative game checkpoints."""
    from providers.astra.native_scene import request_id
    if extension not in ("draft","approval"):
        raise ValueError("Invalid Astra scene artifact type")
    directory=store._safe_root(root)/"astra"
    if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
        raise ValueError("Astra private stage cannot be a symbolic link")
    directory.mkdir(mode=0o700,exist_ok=True)
    return directory/(request_id(pair)+"."+extension+".json")


def _astra_draft(root,pair):
    from providers.astra.native_scene import _session,request_id
    from integrations.adventure_talemate_scene import review_draft
    file=_astra_file(root,pair,"draft")
    if not file.exists():
        return None
    data=store._read(file)
    _,turn,_=_session(pair)
    if (not isinstance(data,dict)
        or set(data)!={"scope","request","pair_sha256","turn_hash","draft",
                       "draft_hash","status","publication_allowed"}
        or data["scope"]!="synthetic"
        or data["request"]!=request_id(pair)
        or data["pair_sha256"]!=pair["sha256"]
        or data["turn_hash"]!=turn["hash"]
        or data["draft_hash"]!=digest(data["draft"])
        or data["status"]!="needs_independent_review"
        or data["publication_allowed"] is not False):
        raise ValueError("Changed Astra native scene draft artifact")
    review_draft(turn,data["draft"],reviewed_hash=data["draft_hash"],
                 evidence="STRUCTURE CHECK ONLY; NOT APPROVED",scope="synthetic")
    return data


def _astra_style_snapshot(directory,pair):
    """Freeze learning BEFORE the bridge queue, so resumed IDs never drift."""
    from providers.astra.native_scene import request_id
    from providers.astra.style_feedback import aggregate,validated_profile
    path=_astra_file(directory,pair,"draft").with_name(
        request_id(pair)+".style.json")
    if path.is_file():
        source=store._read(path)
        if (not isinstance(source,dict)
            or set(source)!={"schema","request","pair_sha256","style"}
            or source["schema"]!=1 or source["request"]!=request_id(pair)
            or source["pair_sha256"]!=pair["sha256"]):
            raise ValueError("Changed Astra preference snapshot")
        return validated_profile(source["style"])
    style=aggregate(directory)
    source={"schema":1,"request":request_id(pair),
            "pair_sha256":pair["sha256"],"style":style}
    store._atomic_json(path,source,immutable=True)
    return style


def astra_submit(root,req,bridge,*,client=None):
    """Only approved player-view plus frozen user feedback reaches Astra."""
    from providers.astra.native_scene import submit
    from providers.astra.client import AstraClient
    with store.locked(root) as directory:
        pair=_astra_pair(directory,req)
        style=_astra_style_snapshot(directory,pair)
    return submit(client or AstraClient(bridge),pair,style=style)


def astra_collect(root,req,bridge,*,client=None,timeout=0):
    """Resume a pending Astra job by stable ID; stage no world or prose writes."""
    from providers.astra.native_scene import receive,request_id
    from providers.astra.client import AstraClient,ProviderPending
    if type(timeout) is not int or not 0<=timeout<=180:
        raise ValueError("Bounded Astra bridge timeout required")
    with store.locked(root) as directory:
        pair=_astra_pair(directory,req)
        existing=_astra_draft(directory,pair)
        if existing is not None:
            return {"scope":"synthetic","status":"needs_independent_review",
                    "draft_hash":existing["draft_hash"],"request":existing["request"],
                    "pair_sha256":pair["sha256"],"publication_allowed":False}
    provider=client or AstraClient(bridge)
    try:
        captured=receive(provider,pair,timeout=timeout)
    except ProviderPending:
        return {"scope":"synthetic","status":"astra_pending",
                "request":request_id(pair),
                "publication_allowed":False}
    with store.locked(root) as directory:
        still=_astra_pair(directory,req)
        if still!=pair:
            raise ValueError("Committed source changed during Astra generation")
        prior=_astra_draft(directory,still)
        if prior is not None and prior!=captured:
            raise ValueError("Astra draft was replaced after first receipt")
        if prior is None:
            store._atomic_json(_astra_file(directory,still,"draft"),
                               captured,immutable=True)
    return {"scope":"synthetic","status":"needs_independent_review",
            "draft_hash":captured["draft_hash"],
            "request":captured["request"],"pair_sha256":pair["sha256"],
            "publication_allowed":False}


def astra_preview(root,req):
    """Operator-only unreleased text, never the player-visible public readout."""
    with store.locked(root) as directory:
        pair=_astra_pair(directory,req)
        captured=_astra_draft(directory,pair)
        if captured is None:
            raise ValueError("Astra has not returned a draft for this approved turn")
        return {"scope":"synthetic","status":"unreviewed_operator_preview",
                "draft_hash":captured["draft_hash"],
                "blocks":copy.deepcopy(captured["draft"]["blocks"]),
                "publication_allowed":False}


def astra_approve(root,req,*,reviewed_hash,evidence):
    """A distinct reviewer confirms Astra's exact submitted narration."""
    from providers.astra.native_scene import approve,readout
    with store.locked(root) as directory:
        pair=_astra_pair(directory,req)
        captured=_astra_draft(directory,pair)
        if captured is None:
            raise ValueError("No exact Astra draft to independently review")
        result=approve(pair,captured["draft"],reviewed_hash=reviewed_hash,
                       evidence=evidence)
        approval_path=_astra_file(directory,pair,"approval")
        if approval_path.exists():
            if store._read(approval_path)!=result["receipt"]:
                raise ValueError("Previously reviewed Astra narrative cannot be replaced")
        else:
            store._atomic_json(approval_path,result["receipt"],immutable=True)
        return readout(pair,result["receipt"])


def astra_readout(root,req):
    """Only individually approved player prose is exposed through this API."""
    from providers.astra.native_scene import readout
    with store.locked(root) as directory:
        pair=_astra_pair(directory,req)
        file=_astra_file(directory,pair,"approval")
        if not file.is_file():
            raise ValueError("Astra narration is not independently approved")
        receipt=store._read(file)
        return readout(pair,receipt)


def astra_feedback(root,req,*,rating,chosen):
    """Learn style from a source-bound draft, never from mutable world state.

    Negative ratings can describe rejected drafts without publishing them.
    Positive praise requires independently approved prose. Feedback never
    changes a player action, original source, NPC memory or canon.
    """
    from providers.astra.native_scene import readout,request_id
    from providers.astra.style_feedback import feedback,aggregate
    with store.locked(root) as directory:
        pair=_astra_pair(directory,req)
        captured=_astra_draft(directory,pair)
        if captured is None:
            raise ValueError("Astra feedback requires an exact saved scene draft")
        receipt_path=_astra_file(directory,pair,"approval")
        if receipt_path.is_file():
            readout(pair,store._read(receipt_path))
        elif rating>=4:
            raise ValueError("Positive Astra feedback requires independently approved prose")
        event=feedback(request=request_id(pair),pair_sha256=pair["sha256"],
                       rating=rating,chosen=chosen)
        path=receipt_path.with_name(request_id(pair)+".feedback.json")
        if path.is_file():
            if store._read(path)!=event:
                raise ValueError("Feedback for one scene is immutable")
        else:
            store._atomic_json(path,event,immutable=True)
        return {"scope":"synthetic","status":"style_feedback_saved",
                "request":event["request"],"rating":event["rating"],
                "tags":event["tags"],"next_style_profile":aggregate(directory),
                "publication_allowed":False}


def astra_status(root,req,bridge):
    """Report Astra queue and human-approval states without any NPC secrets."""
    from providers.astra.native_scene import request_id
    from providers.astra.client import AstraClient
    client=AstraClient(bridge)
    with store.locked(root) as directory:
        pair=_astra_pair(directory,req)
        name=request_id(pair)
        drafted=_astra_draft(directory,pair)
        reviewed=_astra_file(directory,pair,"approval").is_file()
        if reviewed:
            # Even a status call must reject a forged approval.
            from providers.astra.native_scene import readout
            readout(pair,store._read(_astra_file(directory,pair,"approval")))
    return {"scope":"synthetic","astra_bridge":client.bridge_health(),
            "queue":client.status(name),"request":name,
            "draft_ready":drafted is not None,
            "independently_approved":reviewed,
            "publication_allowed":reviewed}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=DEFAULT_ROOT)
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("status")
    sub.add_parser("history")
    sub.add_parser("verify")
    sub.add_parser("world-discover")
    w=sub.add_parser("world-stage")
    w.add_argument("--request",required=True)
    w.add_argument("--choice",required=True)
    w.add_argument("--reviewer",required=True)
    wi=sub.add_parser("world-inspect")
    wi.add_argument("--request",required=True)
    wr=sub.add_parser("world-review")
    wr.add_argument("--request",required=True)
    wr.add_argument("--world-hash",required=True)
    wr.add_argument("--evidence",required=True)
    reject=sub.add_parser("world-reject")
    reject.add_argument("--request",required=True)
    reject.add_argument("--evidence",required=True)
    p=sub.add_parser("propose")
    p.add_argument("--request",required=True)
    p.add_argument("--action",required=True)
    a=sub.add_parser("approve")
    a.add_argument("--request",required=True)
    a.add_argument("--entry",action="append",default=[])
    a.add_argument("--evidence")
    a.add_argument("--fixture-review",action="store_true")
    a.add_argument("--talemate-python",type=Path,required=True)
    a.add_argument("--timeout",type=int,default=600)
    t=sub.add_parser("turn")
    t.add_argument("--request",required=True)
    t.add_argument("--action",required=True)
    t.add_argument("--fixture-review",action="store_true",required=True)
    t.add_argument("--talemate-python",type=Path,required=True)
    t.add_argument("--timeout",type=int,default=600)
    for name in ("astra-submit","astra-collect","astra-preview",
                 "astra-approve","astra-readout","astra-health","astra-status",
                 "astra-feedback"):
        cmd=sub.add_parser(name)
        if name!="astra-health":
            cmd.add_argument("--request",required=True)
        if name in ("astra-submit","astra-collect","astra-health","astra-status"):
            cmd.add_argument("--bridge",type=Path,required=True)
        if name=="astra-collect":
            cmd.add_argument("--timeout",type=int,default=0)
        if name=="astra-approve":
            cmd.add_argument("--draft-hash",required=True)
            cmd.add_argument("--evidence",required=True)
        if name=="astra-feedback":
            cmd.add_argument("--rating",type=int,required=True,choices=(1,2,4,5))
            cmd.add_argument("--tag",action="append",required=True)
    args=parser.parse_args()
    if args.command=="status":
        report=_output_current(args.root)
    elif args.command=="history":
        report=_output_current(args.root,include_source=True)
    elif args.command=="verify":
        report=verify(args.root)
    elif args.command=="world-discover":
        report=world_discover(args.root)
    elif args.command=="world-stage":
        report=world_stage(args.root,args.request,args.choice,args.reviewer)
    elif args.command=="world-inspect":
        report=world_inspect(args.root,args.request)
    elif args.command=="world-review":
        report=world_review(args.root,args.request,args.world_hash,args.evidence)
    elif args.command=="world-reject":
        report=world_reject(args.root,args.request,args.evidence)
    elif args.command=="astra-health":
        from providers.astra.client import AstraClient
        report=AstraClient(args.bridge).bridge_health()
    elif args.command=="astra-status":
        report=astra_status(args.root,args.request,args.bridge)
    elif args.command=="astra-submit":
        report=astra_submit(args.root,args.request,args.bridge)
    elif args.command=="astra-collect":
        report=astra_collect(args.root,args.request,args.bridge,timeout=args.timeout)
    elif args.command=="astra-preview":
        report=astra_preview(args.root,args.request)
    elif args.command=="astra-approve":
        report=astra_approve(args.root,args.request,
            reviewed_hash=args.draft_hash,evidence=args.evidence)
    elif args.command=="astra-readout":
        report=astra_readout(args.root,args.request)
    elif args.command=="astra-feedback":
        report=astra_feedback(args.root,args.request,rating=args.rating,
                              chosen=args.tag)
    elif args.command=="propose":
        report=propose(args.root,args.request,args.action)
    elif args.command=="approve":
        report=approve(args.root,args.request,items=args.entry,evidence=args.evidence,
            fixture_review=args.fixture_review,talemate_python=args.talemate_python,
            timeout=args.timeout)
    else:
        propose(args.root,args.request,args.action)
        report=approve(args.root,args.request,fixture_review=True,
            talemate_python=args.talemate_python,timeout=args.timeout)
    print(json.dumps(report,ensure_ascii=False,sort_keys=True,indent=2))


if __name__=="__main__":
    main()
