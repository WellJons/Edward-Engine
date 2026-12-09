"""Verify the relationship of runtime, imported canon, and optional live Notion.

No writes to either remote service. A metadata match is NOT a full canon sync.
"""
from core.context import ContextError
from core.turns import digest
from integrations.notion_stage import uuid_id, plain


def load_checkpoint(conn,world):
    rows=conn.execute('''
        SELECT w.revision,w.minute,l.status,l.source_id,l.source_scene,l.source_hash,l.endpoint,
               cp.source_id,cp.scene_no,cp.endpoint,s.content_hash,s.properties
        FROM engine.worlds w
        JOIN engine.live_story_runtime l ON l.world=w.id
        JOIN engine.canon_checkpoint cp ON cp.world=engine.canon_graph_world(w.id)
        JOIN engine.canon_source_snapshots s ON (s.batch,s.source_id)=(cp.batch,cp.source_id)
        WHERE w.id=%s
    ''',(world,)).fetchall()
    if len(rows)!=1:
        raise ContextError('Exactly one canon checkpoint required')
    revision,minute,status,source,number,source_hash,endpoint,cp_source,cp_number,cp_endpoint,h,props=rows[0]
    if status!='await_player' or source!=cp_source or number!=cp_number or source_hash!=h or endpoint!=cp_endpoint:
        raise ContextError('Runtime and imported canon checkpoint disagree')
    if not isinstance(props,dict) or props.get('Порядок')!=number or props.get('Статус')!='Текущая' or props.get('Конечная секунда')!=endpoint:
        raise ContextError('Imported scene metadata disagrees with checkpoint')
    return {'scene_id':uuid_id(source),'scene_number':number,'endpoint':endpoint,
            'source_hash':h,'revision':revision,'minute':minute,'status':status}


def public_checkpoint(packet):
    return {'scene_number':packet['scene_number'],'revision':packet['revision'],
            'minute':packet['minute'],'status':packet['status'],
            'snapshot_verified':True,'endpoint_sha256':digest(packet['endpoint'])}


def verify_notion_page(http,checkpoint):
    """Check ID, scene number, status and endpoint; not the entire page body."""
    page=http.call('GET','/pages/'+uuid_id(checkpoint['scene_id']))
    if uuid_id(page.get('id'))!=checkpoint['scene_id'] or any(page.get(k) for k in ('archived','is_archived','in_trash')):
        raise ContextError('Notion page identity or archive status mismatch')
    props=page.get('properties',{})
    number=props.get('Порядок',{}).get('number')
    status_prop=props.get('Статус',{})
    status=(status_prop.get('status') or status_prop.get('select') or {}).get('name')
    endpoint=plain(props.get('Конечная секунда',{}).get('rich_text'))
    if (number,status,endpoint)!=(checkpoint['scene_number'],'Текущая',checkpoint['endpoint']):
        raise ContextError('Notion checkpoint metadata differs from imported snapshot')
    return {'status':'metadata_verified','body_verified':False,'write_tested':False}
