"""Read the actual political model, without installing a generic ruler."""
from core.context import ContextError
from core.political_context import political_context, summarize_politics
from integrations.postgres_context import scalar


def load_political_context(conn,world):
    graph=scalar(conn,'SELECT engine.canon_graph_world(%s)',(world,))
    revision=scalar(conn,'SELECT revision FROM engine.worlds WHERE id=%s',(world,))
    rows=conn.execute('''
      SELECT f.id,f.name,engine.canon_polity_model(f.world,f.id),b.source_hash,
             engine.canon_world_rule(b.rule_id),l.scope,
             jsonb_build_object('food',f.food,'treasury',f.treasury,
                'production',f.production,'upkeep',f.upkeep,'military',f.military,
                'legitimacy',f.legitimacy,'next_due',f.next_due),
             jsonb_build_object(
               'monarchies',(SELECT count(*) FROM engine.monarchies WHERE world=f.world AND faction=f.id),
               'constituents',(SELECT count(*) FROM engine.canon_polity_constituents WHERE world=f.world AND polity=f.id),
               'councils',(SELECT count(*) FROM engine.civic_councils WHERE world=f.world AND faction=f.id),
               'governance',(SELECT count(*) FROM engine.governance_clocks WHERE world=f.world AND faction=f.id),
               'depots',(SELECT count(*) FROM engine.relief_depots WHERE world=f.world AND faction=f.id),
               'livelihoods',(SELECT count(*) FROM engine.civilian_livelihoods WHERE world=f.world AND faction=f.id),
               'affiliations',(SELECT count(*) FROM engine.affiliations WHERE world=f.world AND faction=f.id)),
             engine.diplomatic_ruler(f.world,f.id)
      FROM engine.factions f
      LEFT JOIN engine.canon_polity_bindings b ON (b.world,b.faction)=(f.world,f.id)
      LEFT JOIN engine.live_polity_models l ON (l.world,l.faction,l.rule_id)=(f.world,f.id,b.rule_id)
      WHERE f.world=%s ORDER BY f.id
    ''',(world,)).fetchall()
    states=[dict(zip(('id','name','model','binding_hash','rule','scope','economy','institutions','ruler'),r)) for r in rows]
    archives=conn.execute('''
      SELECT a.id FROM engine.canon_checkpoint cp
      JOIN engine.canon_import_batches b ON b.id=cp.batch
      JOIN engine.canon_import_batches a
        ON (a.world,a.pointer_source,a.current_scene_source)=(b.world,b.pointer_source,b.current_scene_source)
      WHERE cp.world=%s AND a.status='reviewed'
        AND left(a.id,20)='political_reference_'
      ORDER BY a.id
    ''',(graph,)).fetchall()
    if len(archives)!=1:
        raise ContextError('Exactly one reviewed political reference archive required for current checkpoint')
    batch=archives[0][0]
    expected=[r[0] for r in conn.execute('''
      SELECT id FROM engine.canon_catalog WHERE world=%s AND kind='thread'
        AND category='Политическая линия' AND disposition<>'excluded' ORDER BY id
    ''',(graph,)).fetchall()]
    rows=conn.execute('''
      SELECT c.id,s.content_hash,s.title,s.properties->>'Статус',s.properties->>'Приоритет',
         s.properties->>'Когда учитывать',s.properties->>'Драматический долг',
         s.properties->>'Эмоциональный смысл',s.properties->>'Эскалация',
         s.properties->>'Цена игнорирования',s.body
      FROM engine.canon_catalog c JOIN engine.canon_source_snapshots s
        ON s.source_id=c.id AND s.batch=%s
      WHERE c.world=%s AND c.kind='thread' AND c.category='Политическая линия'
        AND c.disposition<>'excluded' AND c.title=s.title
        AND c.source_status=s.properties->>'Статус' AND c.priority=s.properties->>'Приоритет'
        AND c.metadata->>'Когда учитывать'=s.properties->>'Когда учитывать'
        AND c.metadata->>'Драматический долг'=s.properties->>'Драматический долг'
        AND c.metadata->>'Эмоциональный смысл'=s.properties->>'Эмоциональный смысл'
        AND c.metadata->>'Эскалация'=s.properties->>'Эскалация'
        AND c.metadata->>'Цена игнорирования'=s.properties->>'Цена игнорирования'
        AND s.content_hash=md5(s.body||s.properties::text)
      ORDER BY c.id
    ''',(batch,graph)).fetchall()
    threads=[dict(zip(('id','hash','title','status','priority','trigger','debt','meaning','escalation','cost','body'),r)) for r in rows]
    return political_context(revision,states,threads,expected)


def political_audit(conn,world):
    return summarize_politics(load_political_context(conn,world))
