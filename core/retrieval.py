"""Lossless source batching and simple relevance retrieval.

No LLM, embeddings, or network access required. Each excerpt carries exact
source coordinates. Full-source reconstruction is checked before use.
The retrieval score is a heuristic, not evidence that omitted text is irrelevant.
"""
from __future__ import annotations

import re
from collections import defaultdict

from core.turns import canonical_json, digest
from core.context import ContextError


def split_sources(sources, max_chars=16000):
    if type(max_chars) is not int or max_chars < 256:
        raise ValueError('Chunk budget too small')
    chunks = []
    for src in sources:
        body = src['body']
        pos = 0
        while pos < len(body):
            end = min(len(body), pos + max_chars)
            if end < len(body):
                # Prefer paragraph/line breaks, but guarantee forward progress.
                break_at = body.rfind('\n', pos + max_chars // 2, end)
                if break_at >= 0:
                    end = break_at + 1
            text = body[pos:end]
            chunk = {'id':src['id'], 'hash':src['hash'], 'rank':src['rank'],
                     'start':pos, 'end':end, 'text':text}
            chunk['chunk_hash'] = digest(chunk)
            chunks.append(chunk)
            pos = end
    return chunks


def verify_coverage(sources, chunks):
    grouped = defaultdict(list)
    for chunk in chunks:
        grouped[chunk['id']].append(chunk)
    if set(grouped) != {src['id'] for src in sources}:
        raise ContextError('Source coverage mismatch')
    for src in sources:
        pos = 0
        for c in sorted(grouped[src['id']], key=lambda x:x['start']):
            if c['hash'] != src['hash'] or c['rank'] != src['rank'] or c['start'] != pos:
                raise ContextError('Missing or inconsistent source chunk')
            if c['end'] <= pos or c['end'] > len(src['body']) or src['body'][pos:c['end']] != c['text']:
                raise ContextError('Changed source excerpt')
            if digest({k:v for k,v in c.items() if k != 'chunk_hash'}) != c['chunk_hash']:
                raise ContextError('Changed chunk metadata')
            pos = c['end']
        if pos != len(src['body']):
            raise ContextError('Incomplete source')
    return True


def source_batches(chunks, max_chars=65000):
    """Make ordered, JSON-budgeted packets for separate reading stages."""
    batches = []
    current = []
    for c in chunks:
        if len(canonical_json([c])) > max_chars:
            raise ContextError('Single serialized chunk exceeds budget')
        if current and len(canonical_json(current + [c])) > max_chars:
            batches.append(current)
            current = []
        current.append(c)
    if current:
        batches.append(current)
    return batches


def terms(s):
    return set(re.findall(r'\w{3,}', s.casefold()))


def retrieve(chunks, query, limit=8):
    """Return exact relevant excerpts, not a complete context or an LLM summary."""
    if type(limit) is not int or limit < 1:
        raise ValueError('Invalid retrieval limit')
    query_terms = terms(query)
    def score(c):
        return len(query_terms & terms(c['text']))
    relevant = [c for c in chunks if score(c)]
    return sorted(relevant, key=lambda c:(-score(c), c['rank'], c['id'], c['start']))[:limit]
