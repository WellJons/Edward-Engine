"""Verify compact, model-proposed source evidence against full source bodies.

This module never fabricates an application or silently drops a source.
It checks provenance, not whether an application is semantically correct.
The output matches engine.director_require_source_evidence's shape.
"""
from __future__ import annotations

from core.context import ContextError
from core.turns import digest, canonical_json


def compile_source_evidence(bundle, notes, limit=45000):
    packet=bundle['packet']
    if packet.get('scope')!='director_only' or digest(packet)!=bundle['hash']:
        raise ContextError('Director context hash mismatch')
    sources=packet['sources']
    if not isinstance(notes,list) or len(notes)!=len(sources):
        raise ContextError('Exactly one evidence record per required source')
    index={}
    for n in notes:
        if not isinstance(n,dict) or set(n)!={'id','hash','excerpt','application'}:
            raise ContextError('Invalid source evidence shape')
        if not isinstance(n['id'],str) or n['id'] in index:
            raise ContextError('Duplicate source evidence')
        index[n['id']]=n
    result=[]
    for src in sources:
        n=index.get(src['id'])
        if n is None or n['hash']!=src['hash']:
            raise ContextError('Missing or stale source evidence')
        excerpt,app=n['excerpt'],n['application']
        if not isinstance(excerpt,str) or not 30<=len(excerpt)<=300 or not excerpt.strip() or excerpt not in src['body']:
            raise ContextError('Source excerpt must be exact and 30..300 characters')
        if not isinstance(app,str) or not 15<=len(app.strip())<=2000:
            raise ContextError('Explicit application required')
        result.append(n.copy())
    compiler={'source_manifest_hash':packet['manifest_hash'],'source_evidence':result}
    if len(canonical_json(compiler))>limit:
        raise ContextError('Compiled evidence exceeds budget; request shorter applications')
    return {'compiler':compiler,'hash':digest(compiler),'source_count':len(result),
            'requires_semantic_review':True}


def verify_batch_notes(chunks, notes):
    """Require coverage of every chunk before reduction; no claim of comprehension.

    Each note records an exact excerpt or an explicit relevance assessment.
    A reducer still must choose verified evidence for every required source.
    """
    if not isinstance(notes,list) or len(notes)!=len(chunks):
        raise ContextError('Every source chunk needs a reading result')
    mapping={c['chunk_hash']:c for c in chunks}
    if len(mapping)!=len(chunks):
        raise ContextError('Duplicate chunks')
    seen=set()
    for note in notes:
        if not isinstance(note,dict) or set(note)!={'chunk_hash','relevance','excerpt','application'}:
            raise ContextError('Invalid reading result')
        h=note['chunk_hash']
        if not isinstance(h,str) or h not in mapping or h in seen:
            raise ContextError('Unknown or repeated chunk')
        seen.add(h)
        if note['relevance'] not in ('required','supporting','not_selected'):
            raise ContextError('Explicit relevance required')
        app=note['application']
        ex=note['excerpt']
        if not isinstance(app,str) or not 15<=len(app.strip())<=2000:
            raise ContextError('Missing assessment')
        if note['relevance']=='not_selected':
            if ex!='':
                raise ContextError('Unused note must not contain excerpt')
        elif not isinstance(ex,str) or not 30<=len(ex)<=300 or ex not in mapping[h]['text']:
            raise ContextError('Unverified excerpt in reading result')
    return {'coverage':len(seen),'notes_hash':digest(notes),'requires_semantic_review':True}
