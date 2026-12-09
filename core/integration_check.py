"""One local acceptance command: real DB rollback + optional live services.

Synthetic generation/archive data is kept apart from canonical data. Never
send the real checkpoint or source texts to Astra. No live commit is enabled.
"""
from __future__ import annotations

import re
from pathlib import Path
from core.turns import TurnStore,digest
from core.runtime import TurnRuntime
from core.synthetic import SyntheticWorld,FixtureProvider,FixtureReviewer,SyntheticArchive
from core.archive import make_envelope,ArchiveOutbox,RELATION_FIELDS,DELTA_FIELDS
from integrations.checkpoint import load_checkpoint,public_checkpoint,verify_notion_page
from integrations.postgres_context import prepare_rehearsal
from providers.astra.client import AstraClient
from providers.astra.narrative import AstraSceneProvider,AstraSceneReviewer


def synthetic_check(root,request,use_astra=False,client=None,transport=None):
    if not isinstance(request,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,60}',request):
        raise ValueError('Invalid integration check request ID')
    base=Path(root)/'integration-check'/('astra' if use_astra else 'offline')
    store=TurnStore(base/'turns.sqlite3')
    world=SyntheticWorld(base/'world.sqlite3')
    if use_astra:
        client=client if client is not None else AstraClient(Path(root)/'bridge')
        provider,reviewer=AstraSceneProvider(client,timeout=45),AstraSceneReviewer(client,timeout=45)
    else:
        provider,reviewer=FixtureProvider(),FixtureReviewer()
    runtime=TurnRuntime(store,world,provider,reviewer,SyntheticArchive(base/'archive.sqlite3'))
    ident='integration-'+request
    try:
        store.get(ident)
    except KeyError:
        runtime.begin('synthetic-demo',world.revision(),'I approach the bridge',ident)
    result=runtime.run(ident)
    out={'mode':'astra' if use_astra else 'fixture','phase':result['phase'],
         'pending':result.get('pending',False),'request':request,
         'independent_review':False,'canonical_write':False}
    t=store.get(ident)
    history={h['phase']:h['payload'] for h in t['history']}
    out['draft_attempts']=sum(h['phase']=='draft_received' for h in t['history'])
    out['revised']='revision_requested' in history
    if result['phase']!='published':
        if result['phase'] in ('rejected','failed'):
            out['failure']=history[result['phase']]
        return out
    if 'revision_requested' in history:
        out['revision_reason']=history['revision_requested']['reason']
    draft=history['draft_received']['draft']
    receipt=history['committed']['receipt_data']
    if receipt.get('synthetic') is not True or receipt.get('draft_hash')!=digest(draft):
        raise RuntimeError('Invalid synthetic receipt')
    previous='synthetic-previous-'+str(t['revision'])
    envelope=make_envelope({
        'world':'synthetic-demo','receipt':receipt['id'],'previous_source':previous,
        'previous_scene':t['revision'],'scene_number':t['revision']+1,
        'title':'Synthetic bridge rehearsal','world_date':'Synthetic day','location':'Synthetic bridge',
        'prose':draft['text'],'endpoint':draft['endpoint'],'event_ids':draft['event_ids'],
        'relations':{k:[previous] if k=='predecessors' else [] for k in RELATION_FIELDS},
        'deltas':{k:[] for k in DELTA_FIELDS}})
    box=ArchiveOutbox(base/'outbox.sqlite3')
    box.enqueue(envelope)
    out.update(archive_state=box.state(envelope['key'])['state'],
               archive_hash=envelope['hash'],synthetic_revision=world.revision())
    if transport is not None:
        out['notion_stage']=box.deliver(envelope,transport)
    return out


def database_check(conn,world,session='rehearsal'):
    try:
        conn.execute('SET TRANSACTION READ ONLY')
        checkpoint=load_checkpoint(conn,world)
    finally:
        conn.rollback()
    rehearsal=prepare_rehearsal(conn,world,session)
    if rehearsal.get('checkpoint_unchanged') is not True:
        raise RuntimeError('Database rollback was not verified')
    try:
        conn.execute('SET TRANSACTION READ ONLY')
        after=load_checkpoint(conn,world)
    finally:
        conn.rollback()
    if checkpoint!=after:
        raise RuntimeError('Checkpoint changed during diagnostic')
    return checkpoint,{'checkpoint':public_checkpoint(checkpoint),'rehearsal':rehearsal}


def integration_check(root,conn,world,request,*,use_astra=False,notion_http=None,stage=None,client=None):
    # Finish real DB work before any network call to the model.
    checkpoint,database=database_check(conn,world)
    notion={'status':'local_access_not_tested','body_verified':False,'write_tested':False}
    if notion_http is not None:
        notion=verify_notion_page(notion_http,checkpoint)
    result=synthetic_check(root,request,use_astra,client,stage)
    # Re-check after slow external operations. A changed real checkpoint
    # requires a fresh diagnostic, not reuse as authorization to play.
    try:
        conn.execute('SET TRANSACTION READ ONLY')
        after=load_checkpoint(conn,world)
    finally:
        conn.rollback()
    if after!=checkpoint:
        raise RuntimeError('Real checkpoint changed during diagnostic')
    return {'database':database,'notion':notion,'synthetic':result,
            'real_checkpoint_unchanged':True,'live_enabled':False,
            'accepted':result['phase']=='published'}
