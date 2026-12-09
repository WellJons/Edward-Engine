"""Resumable source-reading plan. Exact provenance, not proof of comprehension.

All model input is supplied by a caller-approved provider. This module has
no network access and makes no decision to disclose real canon.
"""
from core.context import ContextError
from core.retrieval import split_sources,verify_coverage,source_batches
from core.evidence import verify_batch_notes,compile_source_evidence
from core.turns import digest,canonical_json


def reading_plan(bundle,chunk_chars=16000,batch_chars=65000):
    packet=bundle['packet']
    if packet.get('scope')!='director_only' or digest(packet)!=bundle['hash']:
        raise ContextError('Invalid source context')
    chunks=split_sources(packet['sources'],max_chars=chunk_chars)
    verify_coverage(packet['sources'],chunks)
    batches=source_batches(chunks,max_chars=batch_chars)
    plan={'context_hash':bundle['hash'],'manifest_hash':packet['manifest_hash'],
          'batches':[{'index':i,'chunks':b,'hash':digest(b)} for i,b in enumerate(batches)]}
    return {'plan':plan,'hash':digest(plan)}


def verify_response(batch,response):
    if not isinstance(response,dict) or set(response)!={'batch_hash','notes'} or response['batch_hash']!=batch['hash']:
        raise ContextError('Response belongs to another reading batch')
    if digest(batch['chunks'])!=batch['hash']:
        raise ContextError('Reading batch changed')
    verify_batch_notes(batch['chunks'],response['notes'])
    return response['notes']


def reduce_reading(bundle,plan,responses):
    p=plan['plan']
    if digest(p)!=plan['hash'] or p['context_hash']!=bundle['hash']:
        raise ContextError('Reading plan does not match context')
    batches=p['batches']
    if not isinstance(responses,list) or len(responses)!=len(batches):
        raise ContextError('Reading incomplete')
    chunks=[c for b in batches for c in b['chunks']]
    verify_coverage(bundle['packet']['sources'],chunks)
    all_notes=[]
    for b,r in zip(batches,responses):
        all_notes.extend(verify_response(b,r))
    mapping={n['chunk_hash']:n for n in all_notes}
    candidates={}
    for c in chunks:
        n=mapping[c['chunk_hash']]
        if n['relevance']=='not_selected':
            continue
        candidates.setdefault(c['id'],[]).append((c,n))
    selected=[]
    for s in bundle['packet']['sources']:
        choices=candidates.get(s['id'],[])
        if not choices:
            raise ContextError('No verified excerpt from required source')
        # Explicit preference, then original source order. No semantic
        # ranking claim; preserve every assessed chunk for later review.
        c,n=min(choices,key=lambda x:(x[1]['relevance']!='required',x[0]['start']))
        selected.append({'id':s['id'],'hash':s['hash'],'excerpt':n['excerpt'],'application':n['application']})
    compiler=compile_source_evidence(bundle,selected)
    return {'compiler':compiler['compiler'],'compiler_hash':compiler['hash'],
            'notes_hash':digest(all_notes),'source_count':compiler['source_count'],
            'chunk_count':len(chunks),'batch_count':len(batches),
            'all_notes':all_notes,'requires_semantic_review':True}
