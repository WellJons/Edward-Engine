"""Local operator interface for draft replies; never modifies canon."""
import argparse
import json
import os
from pathlib import Path
from local_web.store import Store
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",type=Path,default=Path.home()/".edward-local")
    sub=p.add_subparsers(dest="command",required=True)
    canon=sub.add_parser("canon-preview",help="Read-only Notion canon relation check; no local DB or canon writes")
    canon.add_argument("--current-point",required=True)
    canon.add_argument("--current-scene",help="Optional exact scene; otherwise resolve active pointer")
    canon.add_argument("--entity",action="append",default=[])
    canon.add_argument("--predecessors",type=int,default=3)
    canon.add_argument("--per-relation",type=int,default=3)
    refresh=sub.add_parser("canon-refresh",help="Save private read-only source memory; no story mutation")
    for key in ("runbook","protocol","v5","narrative-package","current-point"):
        refresh.add_argument("--"+key,required=True)
    refresh.add_argument("--current-scene",help="Optional exact scene; otherwise resolve active pointer")
    refresh.add_argument("--predecessors",type=int,default=3)
    sub.add_parser("canon-memory-status",help="Inspect local cached source counts; no network")
    search=sub.add_parser("canon-memory-find",help="Retrieve private exact source excerpts locally")
    search.add_argument("--query",required=True)
    search.add_argument("--out",type=Path,required=True)
    recall=sub.add_parser("canon-memory-recall",help="Automatically select related historical sources and retrieve exact private excerpts")
    recall.add_argument("--query",required=True)
    recall.add_argument("--out",type=Path,required=True)
    recall.add_argument("--max-new",type=int,default=8)
    recall.add_argument("--archive",action="store_true",help="Search all earlier canonical scene metadata and relevant bodies")
    recall.add_argument("--refresh-index",action="store_true",help="Refresh archive metadata even at the same scene")
    anchor=sub.add_parser("canon-resume-anchor",help="Locate an exact historical stopping point in private cached scene sources")
    anchor.add_argument("--scene",required=True)
    anchor.add_argument("--block")
    anchor.add_argument("--quote-file",required=True,type=Path)
    index=sub.add_parser("canon-memory-relations",help="List cached entity relation IDs privately, without network")
    index.add_argument("--entity",required=True)
    index.add_argument("--relation",required=True)
    index.add_argument("--out",type=Path,required=True)
    expand=sub.add_parser("canon-memory-expand",help="Fetch selected linked pages into private cached memory")
    expand.add_argument("--entity",required=True)
    expand.add_argument("--relation",required=True)
    expand.add_argument("--page",action="append",required=True)
    history=sub.add_parser("canon-history-document",help="Export exact earlier scene excerpt for prepare_live_history review")
    history.add_argument("--scene",required=True)
    history.add_argument("--block")
    history.add_argument("--quote-file",required=True,type=Path)
    history.add_argument("--out",required=True,type=Path)
    publication=sub.add_parser("canon-publish-pending",help="Reconcile a committed SQL scene with its reviewed Notion changes")
    publication.add_argument("--world",required=True)
    publication.add_argument("--source",required=True)
    publication.add_argument("--point",required=True)
    publication.add_argument("--review",type=Path,help="Optional legacy review JSON; otherwise reuse committed SQL review")
    sub.add_parser("pending")
    sub.add_parser("native-enable")
    sub.add_parser("native-status")
    n=sub.add_parser("native-job-export");n.add_argument("--out",required=True,type=Path)
    n=sub.add_parser("native-job-approve");n.add_argument("--request",required=True);n.add_argument("--world-hash",required=True);n.add_argument("--entry",action="append",required=True);n.add_argument("--evidence",required=True)
    n=sub.add_parser("native-job-retry");n.add_argument("--request",required=True)
    n=sub.add_parser("native-base");n.add_argument("--out",required=True,type=Path)
    n=sub.add_parser("native-publish");n.add_argument("--request",required=True);n.add_argument("--file",required=True,type=Path)
    n=sub.add_parser("native-astra-draft");n.add_argument("--request",required=True)
    for key in ("candidate","approval","bridge","out"):n.add_argument("--"+key,required=True,type=Path)
    sub.add_parser("world-status")
    w=sub.add_parser("world-install");w.add_argument("--file",required=True,type=Path);w.add_argument("--expected",required=True,help="Current public reference digest, or none for first import")
    b=sub.add_parser("backup"); b.add_argument("--out",type=Path,required=True)
    r=sub.add_parser("reply")
    r.add_argument("--request",required=True); r.add_argument("--file",type=Path,required=True)
    a=p.parse_args()
    if a.command=="canon-preview":
        token=os.environ.get("EDWARD_NOTION_TOKEN")
        if not token:p.error("Set EDWARD_NOTION_TOKEN in this shell; the token is never saved")
        from core.archive import ArchiveError,ArchivePending
        from integrations.notion_canon_reader import NotionCanonReader,public_summary
        try:
            reader=NotionCanonReader.from_token(token)
            snapshot=reader.read_story_context(current_point_id=a.current_point,
                current_scene_id=a.current_scene,predecessor_limit=a.predecessors)
            entities=[reader.read_entity_context(ident,per_relation_limit=a.per_relation)
                for ident in a.entity]
            print(json.dumps(public_summary(snapshot,entities),ensure_ascii=False,
                allow_nan=False,indent=2))
        except (ArchiveError,ArchivePending,ValueError) as exc:
            p.error("Notion preview failed: "+str(exc))
        return
    if a.data.resolve().is_relative_to(Path(__file__).resolve().parents[1]): p.error("Data must be outside repository")
    if a.command=="canon-publish-pending":
        token=os.environ.get("EDWARD_NOTION_TOKEN")
        if not token:p.error("Set EDWARD_NOTION_TOKEN in this shell")
        if a.review is not None and a.review.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
            p.error("Use a private review file outside checkout")
        from core.archive import ArchiveError
        from edward_director import connect
        from integrations.notion_stage import NotionHTTP
        from integrations.notion_canon_reconcile import publish_and_reconcile
        try:
            review=None if a.review is None else json.loads(a.review.read_text(encoding="utf-8-sig"))
            if a.review is not None and (not isinstance(review,dict) or set(review)!={"metadata","updates"}):
                raise ArchiveError("Expected reviewed metadata and updates")
            with connect() as conn:
                try:
                    conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                    result=publish_and_reconcile(conn,a.world,review["metadata"] if review else None,http=NotionHTTP(token),
                        source=a.source,point=a.point,updates=review["updates"] if review else None,outbox_dir=a.data)
                finally:conn.rollback()
            print(json.dumps(result,ensure_ascii=False))
        except (ArchiveError,ValueError,OSError) as exc:
            p.error("Notion reconciliation incomplete: "+str(exc))
        return
    if a.command in ("canon-refresh","canon-memory-status","canon-memory-find","canon-resume-anchor",
                      "canon-memory-relations","canon-memory-expand","canon-history-document","canon-memory-recall"):
        from core.archive import ArchiveError
        from local_web import canon_memory
        from integrations.notion_canon_reader import NotionCanonReader
        try:
            if a.command=="canon-refresh":
                token=os.environ.get("EDWARD_NOTION_TOKEN")
                if not token:p.error("Set EDWARD_NOTION_TOKEN in this shell")
                reader=NotionCanonReader.from_token(token)
                result=canon_memory.refresh(a.data,reader,runbook=a.runbook,protocol=a.protocol,
                    v5=a.v5,narrative_package=a.narrative_package,current_point=a.current_point,
                    current_scene=a.current_scene,predecessors=a.predecessors)
            elif a.command=="canon-memory-status":
                result=canon_memory.summary(canon_memory.load(a.data))
            elif a.command=="canon-memory-expand":
                token=os.environ.get("EDWARD_NOTION_TOKEN")
                if not token:p.error("Set EDWARD_NOTION_TOKEN in this shell")
                result=canon_memory.expand(a.data,NotionCanonReader.from_token(token),
                    entity_id=a.entity,relation=a.relation,page_ids=a.page)
            elif a.command in ("canon-resume-anchor","canon-history-document"):
                if a.quote_file.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
                    p.error("Use a private quote file outside checkout")
                if a.quote_file.stat().st_size>16000:p.error("Scene quote file too large")
                quote=a.quote_file.read_text(encoding="utf-8-sig").rstrip("\r\n")
                cached=canon_memory.load(a.data)
                if a.command=="canon-resume-anchor":
                    result=canon_memory.resume_anchor(cached,a.scene,quote,block_id=a.block)
                else:
                    if a.out.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
                        p.error("Use a private output file outside checkout")
                    doc=canon_memory.history_document(cached,a.scene,quote,block_id=a.block)
                    a.out.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
                    fd=os.open(a.out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                    with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump([doc],f,ensure_ascii=False,allow_nan=False)
                    result={"status":"private_history_document_saved","review_required":True}
            elif a.command=="canon-memory-relations":
                if a.out.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
                    p.error("Use a private output file outside checkout")
                result=canon_memory.related_index(canon_memory.load(a.data),a.entity,a.relation)
                a.out.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
                fd=os.open(a.out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump(result,f,ensure_ascii=False,allow_nan=False)
                result={"status":"private_relation_index_saved","count":len(result["sources"])}
            else:
                if a.out.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
                    p.error("Use a private output file outside checkout")
                if a.command=="canon-memory-recall":
                    token=os.environ.get("EDWARD_NOTION_TOKEN")
                    if not token:p.error("Set EDWARD_NOTION_TOKEN in this shell")
                    reader=NotionCanonReader.from_token(token)
                    if a.archive:
                        result=canon_memory.recall_archive(a.data,reader,a.query,max_new=a.max_new,refresh_index=a.refresh_index)
                    else:
                        if a.refresh_index:p.error("--refresh-index requires --archive")
                        result=canon_memory.recall_related(a.data,reader,a.query,max_new=a.max_new)
                else:
                    result=canon_memory.excerpts(canon_memory.load(a.data),a.query)
                a.out.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
                fd=os.open(a.out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump(result,f,ensure_ascii=False,allow_nan=False)
                result={"status":"private_excerpts_saved","count":len(result["excerpts"]),**{k:result[k] for k in ("fetched_count","added_count","skipped_nonhistorical_count","indexed_scene_count","cached_body_count") if k in result}}
            print(json.dumps(result,ensure_ascii=False,allow_nan=False))
        except (ArchiveError,ValueError,OSError) as exc:
            p.error("Notion source memory unavailable: "+str(exc))
        return
    s=Store(a.data/"chat.sqlite3")
    if a.command=="pending": print(json.dumps(s.page("chronicles")["active"],ensure_ascii=False))
    elif a.command=="native-enable":
        s.enable_native();print(json.dumps(s.native_status()))
    elif a.command=="native-status":print(json.dumps(s.native_status()))
    elif a.command=="native-job-export":
        from local_web.jobs import Jobs,sealed
        if a.out.resolve().is_relative_to(Path(__file__).resolve().parents[1]):p.error("Use private output outside checkout")
        job=Jobs(s).current()
        if job is None:print("No pending native job.")
        else:
            raw=sealed(job).encode("utf-8")
            a.out.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            fd=os.open(a.out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,"wb") as f:f.write(raw)
            print("Private job exported.")
    elif a.command=="native-job-approve":
        from local_web.jobs import Jobs
        from integrations.adventure_turn_review import approve
        jobs=Jobs(s);row=jobs.current()
        if not row or row["request_id"]!=a.request or row["stage"]!="world_review":p.error("Exact job awaiting world review required")
        entries={}
        for item in a.entry:
            ident,sep,h=item.partition(":")
            if not sep or not ident.isdecimal() or int(ident) in entries:p.error("Use unique ID:SHA256 entries")
            entries[int(ident)]=h
        receipt=approve(row["candidate"],base=s.native_base(),reviewed_hashes=entries,world_hash=a.world_hash,evidence=a.evidence,scope="synthetic")
        jobs.approve(a.request,receipt)
        print("World reviewed. Worker can prepare narrative draft.")
    elif a.command=="native-job-retry":
        from local_web.jobs import Jobs
        Jobs(s).retry_proposal(a.request);print("Explicit local proposal retry queued.")
    elif a.command=="native-base":
        if a.out.resolve().is_relative_to(Path(__file__).resolve().parents[1]):p.error("Use private output outside repository")
        base=s.native_base()
        if base is None:print("No approved native base yet.")
        else:
            raw=json.dumps(base,ensure_ascii=False,allow_nan=False).encode("utf-8")
            a.out.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            fd=os.open(a.out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,"wb") as f:f.write(raw)
            print("Private native base exported.")
    elif a.command=="native-astra-draft":
        root=Path(__file__).resolve().parents[1]
        if any(v.resolve().is_relative_to(root) for v in (a.candidate,a.approval,a.bridge,a.out)) or a.out.exists():
            p.error("Use private files/bridge and a new output outside the checkout")
        base=s.native_base()
        pending=s.page("chronicles")["active"]
        if not pending or pending["request_id"]!=a.request or pending["status"]!="queued":p.error("Exact pending native request required")
        candidate,approval=[json.loads(v.read_text(encoding="utf-8-sig")) for v in (a.candidate,a.approval)]
        if candidate["packet"]["action"]!=pending["user_text"]:p.error("Candidate action differs from queued request")
        if s.world_review_required():
            from local_web.jobs import Jobs
            row=Jobs(s).current()
            if not row or row["request_id"]!=a.request or row["stage"] not in ("approved","drafting","narrative_review") or row["candidate"]!=candidate or row["approval"]!=approval:
                p.error("Exact approved world job required before Astra")
        from local_web.jobs import Jobs
        job=Jobs(s).current()
        exact=job and job["request_id"]==a.request and job["candidate"]==candidate and job["approval"]==approval
        style=job["policy"].get("narrator_style",1) if exact and job["policy"] else 1
        from local_web.astra_narrator import draft,draft_from_context
        from local_web.source_direction import enabled,saved
        from providers.astra.client import ProviderPending
        try:
            if enabled(s):
                from local_web.jobs import Jobs
                from integrations.adventure_narrative_context import export_context
                row=Jobs(s).current()
                if not row or row["request_id"]!=a.request or row["stage"] not in ("approved","drafting","narrative_review") or row["candidate"]!=candidate or row["approval"]!=approval:
                    p.error("Exact approved source direction job required")
                ctx=export_context(candidate,approval,base=base)
                result=draft_from_context(ctx,bridge=a.bridge,source_plan=saved(s,a.request,ctx),style_version=style)
            else:result=draft(candidate,approval,base=base,bridge=a.bridge,style_version=style)
        except ProviderPending:
            print("Astra request pending; repeat the same command to check, not resubmit.")
            return
        a.out.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        fd=os.open(a.out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump(result,f,ensure_ascii=False,allow_nan=False)
        print("Private narrative draft saved. Independent review required before publication.")
    elif a.command=="native-publish":
        if a.file.resolve().is_relative_to(Path(__file__).resolve().parents[1]):p.error("Use private reviewed bundle outside repository")
        if a.file.stat().st_size>64*1024*1024:p.error("Bundle too large")
        print(json.dumps(s.native_publish(a.request,json.loads(a.file.read_text(encoding="utf-8-sig")))))
    elif a.command=="world-status":
        world=s.world_reference()
        print(json.dumps({"digest":world["digest"],"revision":world["reference"]["revision"]} if world else None))
    elif a.command=="world-install":
        if a.file.resolve().is_relative_to(Path(__file__).resolve().parents[1]):p.error("Use a reviewed private file outside repository")
        world=s.install_world_reference(json.loads(a.file.read_text(encoding="utf-8-sig")),expected=None if a.expected=="none" else a.expected)
        print(json.dumps({"digest":world["digest"],"revision":world["reference"]["revision"],"canonical":False}))
    elif a.command=="backup":
        if a.out.resolve().is_relative_to(Path(__file__).resolve().parents[1]): p.error("Backup must be outside repository")
        print(s.backup(a.out))
    else:
        s.director_reply(a.request,a.file.read_text(encoding="utf-8-sig"))
        print("Draft recorded; no canonical write.")
if __name__=="__main__": main()
