"""Context contracts: preserve provenance, never silently truncate canon.

Inspired by Concordia's observation/agent components and Talemate's
character knowledge separation. This implementation is original.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any

from core.turns import canonical_json, digest


class ContextError(ValueError):
    pass


def _text(x, name):
    if not isinstance(x, str) or not x.strip():
        raise ContextError(f'Missing {name}')
    return x


def _object(x, name):
    if not isinstance(x, dict):
        raise ContextError(f'Invalid {name}')
    return x


@dataclass(frozen=True)
class Source:
    id: str
    rank: int
    hash: str
    title: str
    body: str

    @classmethod
    def from_engine(cls, requirement, payload):
        _object(requirement, 'source requirement')
        _object(payload, 'source')
        if (payload.get('id'), payload.get('hash')) != (requirement.get('id'), requirement.get('hash')):
            raise ContextError('Source ID or hash does not match manifest')
        rank = requirement.get('rank')
        if type(rank) is not int or rank < 1:
            raise ContextError('Invalid source rank')
        return cls(_text(payload['id'], 'source id'), rank,
                   _text(payload['hash'], 'source hash'),
                   _text(payload.get('title'), 'source title'),
                   _text(payload.get('body'), 'source body'))


def ordered_manifest(manifest):
    _object(manifest, 'manifest')
    if manifest.get('status') != 'ready':
        raise ContextError('Canonical source manifest not ready')
    _text(manifest.get('manifest_hash'), 'manifest hash')
    entries = manifest.get('sources')
    if not isinstance(entries, list) or not entries:
        raise ContextError('Empty manifest')
    if any(not isinstance(x, dict) or type(x.get('rank')) is not int or
           x['rank'] < 1 or not isinstance(x.get('id'), str) or not x['id'].strip() or
           not isinstance(x.get('hash'), str) or not x['hash'].strip() for x in entries):
        raise ContextError('Invalid source entry')
    if len({x['id'] for x in entries}) != len(entries):
        raise ContextError('Duplicate source')
    return sorted(entries, key=lambda x: (x['rank'], x['id']))


def compile_director_context(scene, source_payloads, player_input, limit=90000):
    """Build a director-only packet. Caller must never send it as an NPC prompt."""
    _object(scene, 'scene')
    requirements = ordered_manifest(scene.get('source_manifest'))
    if len(source_payloads) != len(requirements):
        raise ContextError('Missing canonical sources')
    sources = [Source.from_engine(req, actual) for req, actual in zip(requirements, source_payloads)]
    events = scene.get('events')
    if not isinstance(events, list) or not events:
        raise ContextError('No viewer-visible evidence')
    ids = [e.get('id') for e in events if isinstance(e, dict)]
    if len(ids) != len(events) or any(type(x) is not int for x in ids) or len(set(ids)) != len(ids):
        raise ContextError('Invalid event IDs')
    packet = {
        'scope': 'director_only',
        'scene': _text(scene.get('id'), 'scene ID'),
        'revision': scene['revision'],
        'manifest_hash': scene['source_manifest']['manifest_hash'],
        'player_input': _text(player_input, 'player input'),
        'visible_events': events,
        'sources': [vars(x) for x in sources],
        'role': scene.get('role'),
        'pacing': scene.get('pacing'),
        'earned_anchors': scene.get('earned_anchors'),
        'earned_motifs': scene.get('earned_motifs'),
        'narrative_time': scene.get('narrative_time'),
    }
    encoded = canonical_json(packet)
    if len(encoded) > limit:
        raise ContextError('Canon exceeds current context budget; explicit retrieval/compression required')
    return {'packet': packet, 'hash': digest(packet), 'characters': len(encoded)}


# Never include the director packet or another actor's private packet here.
def compile_actor_context(actor, packet, situation, limit=60000):
    _text(actor, 'actor')
    _object(packet, 'agent packet')
    if packet.get('actor') != actor:
        raise ContextError('Agent identity mismatch')
    if not isinstance(situation, list):
        raise ContextError('Actor observations must be explicitly supplied')
    for item in situation:
        if not isinstance(item, dict) or item.get('observer') != actor:
            raise ContextError('Observation not assigned to this actor')
    # The DB packet itself is authoritative for allowed intents. Missing
    # intents means this actor is not ready for the generative decision loop.
    intents = packet.get('allowed_intents')
    if not isinstance(intents, list) or not intents or any(not isinstance(x, str) for x in intents):
        raise ContextError('Agent intent contract missing')
    data = {'scope': 'private_actor', 'actor': actor,
            'own_state': packet, 'observations': situation}
    if len(canonical_json(data)) > limit:
        raise ContextError('Actor packet exceeds budget')
    return {'packet': data, 'hash': digest(data)}


def validate_intent(response, actor_context):
    """Validate a proposal, not an outcome; actual rules execute in the engine."""
    _object(response, 'intent')
    context = actor_context['packet']
    if context.get('scope') != 'private_actor':
        raise ContextError('Wrong context scope')
    if set(response) != {'actor','intent','description','context_hash'}:
        raise ContextError('Unexpected intent fields')
    if response['actor'] != context['actor'] or response['context_hash'] != actor_context['hash']:
        raise ContextError('Intent refers to a different actor or context')
    if response['intent'] not in context['own_state']['allowed_intents']:
        raise ContextError('Intent not allowed')
    _text(response['description'], 'intent description')
    return response
