"""Read the actual committed SQL scene, never commit/ack a canonical scene."""
from core.archive import ArchiveError, make_envelope


def pending_scene(conn,world,*,with_review=False):
    columns=',a.review' if with_review else ''
    row=conn.execute('''
      SELECT l.source_id,l.source_scene,l.last_receipt,l.endpoint,
             a.prose,a.endpoint,r.event_ids,t.request_id'''+columns+'''
      FROM engine.live_story_runtime l
      JOIN engine.scene_archive a ON (a.world,a.id)=(l.world,l.last_receipt)
      JOIN engine.scene_receipts r ON (r.world,r.id)=(l.world,l.last_receipt)
      JOIN engine.live_story_turns t ON (t.world,t.receipt)=(l.world,l.last_receipt)
      WHERE l.world=%s AND l.status='notion_pending' AND t.status='committed'
    ''',(world,)).fetchall()
    if len(row)!=1:
        raise ArchiveError('Exactly one committed pending scene required')
    source,number,receipt,endpoint,prose,archive_endpoint,events,request=row[0][:8]
    if endpoint!=archive_endpoint:
        raise ArchiveError('Committed endpoint differs from runtime')
    scene={'world':world,'receipt':receipt,'previous_source':source,
            'previous_scene':number,'scene_number':number+1,
            'prose':prose,'endpoint':endpoint,'event_ids':list(events)}
    return (scene,row[0][8]) if with_review else scene


def stage_envelope(conn,world,metadata):
    # Metadata must come from the reviewed scene compiler, not guessed by
    # the archive adapter. All engine-owned fields are read from SQL.
    committed=pending_scene(conn,world)
    if not isinstance(metadata,dict) or set(metadata)&set(committed):
        raise ArchiveError('Metadata cannot override committed scene')
    return make_envelope(committed|metadata)
