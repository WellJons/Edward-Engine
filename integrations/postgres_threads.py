"""Read the current canonical thread ledger from the authoritative graph."""
from core.context import ContextError
from core.threads import thread_brief


def load_threads(conn,world,manifest):
    # Not a second narrative-thread database. Use the existing canon graph.
    row=conn.execute('''
      SELECT cp.world,cp.batch,cp.source_id
      FROM engine.canon_checkpoint cp
      WHERE cp.world=engine.canon_graph_world(%s)
    ''',(world,)).fetchone()
    if not row:
        raise ContextError('Canonical graph checkpoint missing')
    graph,batch,current=row
    rows=conn.execute('''
      SELECT r.id,s.content_hash,c.title,r.status,r.priority,
             r.trigger_context,r.dramatic_debt,r.emotional_meaning,r.cost_of_ignoring,
             EXISTS(SELECT 1 FROM engine.canon_index_edges e
               WHERE e.world=r.world AND
                 ((e.source_id=%s AND e.target_id=r.id) OR
                  (e.source_id=r.id AND e.target_id=%s)))
      FROM engine.canon_thread_records r
      JOIN engine.canon_catalog c ON (c.world,c.id)=(r.world,r.id)
      JOIN engine.canon_source_snapshots s ON (s.batch,s.source_id)=(r.batch,r.source_id)
      WHERE r.world=%s AND r.batch=%s AND c.disposition<>'excluded'
        AND c.kind='thread' AND r.status=c.source_status AND r.priority=c.priority
      ORDER BY r.id
    ''',(current,current,graph,batch)).fetchall()
    fields=('id','hash','title','status','priority','trigger_context','dramatic_debt',
            'emotional_meaning','cost_of_ignoring','directly_related')
    records=[dict(zip(fields,r)) for r in rows]
    # Require indexed, current records for every thread source the SQL
    # manifest actually requested; also require directly linked critical debts.
    ids=[m['id'] for m in manifest['sources']]
    required=conn.execute('''
      SELECT c.id FROM engine.canon_catalog c
      WHERE c.world=%s AND c.kind='thread' AND c.disposition<>'excluded'
        AND (c.id=ANY(%s) OR
          (c.source_status='Активна' AND c.priority='Критический' AND
           EXISTS(SELECT 1 FROM engine.canon_index_edges e WHERE e.world=c.world AND
             ((e.source_id=%s AND e.target_id=c.id) OR (e.source_id=c.id AND e.target_id=%s)))))
    ''',(graph,ids,current,current)).fetchall()
    return thread_brief(manifest['manifest_hash'],manifest['sources'],records,[r[0] for r in required])
