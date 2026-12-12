"""Commit an already reviewed live scene and its Notion plan atomically.

No new game mechanic, narrator call, or SQL schema. The caller owns the
transaction and the existing V5 review. This module is not a live narrator.
"""
from core.archive import ArchiveError
from integrations.notion_canon_reconcile import attach_publication_plan, committed_publication_plan
from integrations.postgres_context import scalar


def _prepared_projection(conn,world,scene,prose,endpoint):
    """Use authoritative prepared event IDs, never a model's guessed receipt."""
    row=conn.execute("""
        SELECT l.source_id,l.source_scene,p.event_ids
        FROM engine.live_story_runtime l
        JOIN engine.story_sessions s ON s.world=l.world AND s.id='rehearsal'
        JOIN engine.director_plans p ON (p.world,p.id)=(s.world,s.pending_scene)
        JOIN engine.worlds w ON w.id=l.world
        WHERE l.world=%s AND l.status='turn_open' AND p.id=%s
          AND p.state='draft' AND p.revision=w.revision
        FOR UPDATE OF l
    """,(world,scene)).fetchone()
    if row is None:
        raise ArchiveError("Expected the existing prepared live scene")
    source,number,events=row
    committed={"world":world,"receipt":scene,"previous_source":source,
        "previous_scene":number,"scene_number":number+1,"prose":prose,
        "endpoint":endpoint,"event_ids":list(events)}
    return committed


def _commit(conn,committed,review,metadata,updates):
    world,scene,prose,endpoint=(committed[k] for k in ("world","receipt","prose","endpoint"))
    extended=attach_publication_plan(review,committed,metadata,updates)
    from psycopg.types.json import Jsonb
    result=scalar(conn,"SELECT engine.live_story_commit_turn(%s,%s,%s,%s,%s)",
        (world,scene,prose,endpoint,Jsonb(extended)))
    # SQL must retain the plan verbatim in the same transaction. On failure
    # caller rolls back; no remote Notion writes before durable SQL commit.
    envelope,changes=committed_publication_plan(conn,world)
    if envelope["hash"]!=extended["notion_projection"]["envelope_hash"] or changes!=extended["notion_projection"]["updates"]:
        raise ArchiveError("SQL did not preserve the exact scene projection")
    if result.get("live_status")!="notion_pending":
        raise ArchiveError("Expected committed pending Notion state")
    return result


def commit_with_projection(conn,world,scene,prose,endpoint,review,metadata,updates):
    """Commit a previously reviewed explicit plan."""
    committed=_prepared_projection(conn,world,scene,prose,endpoint)
    return _commit(conn,committed,review,metadata,updates)


def commit_director_result(conn,world,scene,prose,endpoint,review,*,memory,authored):
    """Consume publication fields supplied alongside the existing scene result."""
    from integrations.notion_projection_plan import prepare_projection
    committed=_prepared_projection(conn,world,scene,prose,endpoint)
    metadata,updates=prepare_projection(memory,committed,authored)
    return _commit(conn,committed,review,metadata,updates)


def resume_publication(conn,world,*,http,source,point,outbox_dir):
    """After durable SQL commit, publish the stored plan with no regeneration.

    A read-only connection is sufficient; source reimport and SQL ack are
    still a separate boundary, so this never claims a new turn is enabled.
    """
    from integrations.notion_canon_reconcile import publish_and_reconcile
    return publish_and_reconcile(conn,world,http=http,source=source,
        point=point,outbox_dir=outbox_dir)


def complete_director_result(connect,world,scene,prose,endpoint,review,*,memory,authored,
                             http,source,point,outbox_dir):
    """One synchronous call for the accepted scene and its Notion projection.

    If Notion fails, the SQL scene remains committed and notion_pending.
    Recover via resume_publication, not another simulation/model call.
    The connection factory must provide caller-owned psycopg connections.
    """
    with connect() as conn:
        result=commit_director_result(conn,world,scene,prose,endpoint,review,
            memory=memory,authored=authored)
        conn.commit()
    with connect() as conn:
        try:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            publication=resume_publication(conn,world,http=http,source=source,
                point=point,outbox_dir=outbox_dir)
        finally:
            conn.rollback()
    return {"commit":result,"publication":publication,"canonical_ack_allowed":False}
