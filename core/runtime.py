"""Resumable turn orchestration, with explicit synthetic/live boundary.

Adapters must be idempotent on turn ID, including commit and sync. No live
adapter is enabled here. Persist results before moving to the next phase.
"""
from __future__ import annotations

from core.turns import digest, TurnConflict
from core.direction import validate_direction
from providers.astra.client import ProviderPending, ProviderError


class RuntimeErrorState(RuntimeError):
    pass


class TurnRuntime:
    def __init__(self, store, world, provider, reviewer, archive):
        self.store = store
        self.world = world
        self.provider = provider
        self.reviewer = reviewer
        self.archive = archive

    def begin(self, world, revision, player_input, request_id):
        # Never route a real story through a synthetic acknowledgement.
        if not all(getattr(x, 'synthetic_only', False) is True for x in
                   (self.world, self.provider, self.reviewer, self.archive)):
            raise RuntimeErrorState('Only the complete synthetic adapter set is enabled')
        return self.store.create(world,revision,player_input,'rehearsal',request_id)

    def advance(self, ident):
        t = self.store.get(ident)
        if t['mode'] != 'rehearsal' or not all(
            getattr(x, 'synthetic_only', False) is True for x in
            (self.world,self.provider,self.reviewer,self.archive)
        ):
            raise RuntimeErrorState('Live runtime not enabled')
        p = t['phase']
        history = {h['phase']:h['payload'] for h in t['history']}
        def move(target, payload=None):
            return self.store.transition(ident,p,target,payload)
        if p == 'created':
            prepared = self.world.prepare(t)
            if prepared['revision'] != t['revision']:
                raise RuntimeErrorState('World revision mismatch')
            validate_direction(prepared['direction'], prepared['brief'])
            move('prepared',{'context_hash':digest(prepared),'context':prepared})
        elif p == 'prepared':
            # Persist the request ID BEFORE performing the external submission.
            move('submitted',{'provider_request':'scene-'+digest(ident)[:48]})
        elif p == 'revision_requested':
            # A new generation is intentional only after a recorded rejection.
            # The request ID remains stable across interruption and restart.
            revision = history[p]
            move('submitted',{'provider_request':'repair-'+digest([ident,revision['draft_hash']])[:48],
                              'repair':True})
        elif p == 'submitted':
            prepared = history['prepared']['context']
            if digest(prepared) != history['prepared']['context_hash']:
                raise RuntimeErrorState('Stored context changed')
            request = history['submitted']['provider_request']
            try:
                if history['submitted'].get('repair'):
                    self.provider.submit_revision(request,prepared,history['draft_received']['draft'],history['revision_requested']['review'])
                else:
                    self.provider.submit(request,prepared)
                draft = self.provider.receive(request)
            except ProviderPending:
                return {'phase':p,'pending':True,'id':ident}
            except ProviderError as exc:
                move('failed',{'reason':type(exc).__name__})
                return {'phase':'failed','id':ident}
            move('draft_received',{'draft':draft})
        elif p == 'draft_received':
            draft=history[p]['draft']
            context=history['prepared']['context']
            try:
                review=self.reviewer.review(context,draft)
            except ProviderPending:
                return {'phase':p,'pending':True,'id':ident}
            except ProviderError:
                return {'id':ident,'phase':move('rejected',{'reason':'Review provider failed'})['phase']}
            if review.get('draft_hash') != digest(draft) or review.get('context_hash') != digest(context):
                raise RuntimeErrorState('Review is for a different draft or context')
            if review.get('accepted') is not True:
                reason=review.get('reason','Review rejected')
                if (review.get('accepted') is False and review.get('repairable') is True
                    and 'revision_requested' not in history
                    and callable(getattr(self.provider,'submit_revision',None))):
                    move('revision_requested',{'reason':reason,'draft_hash':digest(draft),'review':review})
                else:
                    move('rejected',{'reason':reason,'review':review})
            else:
                move('validated',{'draft_hash':digest(draft),'validation':True,'review':review})
        elif p == 'validated':
            draft=history['draft_received']['draft']
            context=history['prepared']['context']
            receipt=self.world.commit(t,context,draft,history[p]['review'])
            if receipt.get('synthetic') is not True or receipt.get('draft_hash') != digest(draft):
                raise RuntimeErrorState('Invalid synthetic receipt')
            move('committed',{'receipt':receipt['id'],'receipt_data':receipt})
        elif p == 'committed':
            receipt=history[p]['receipt_data']
            ack=self.archive.sync(ident,receipt,history['draft_received']['draft'])
            if ack.get('receipt') != receipt['id'] or ack.get('synthetic') is not True:
                raise RuntimeErrorState('Invalid synthetic archive acknowledgement')
            move('synced',{'source_id':ack['id'],'source_hash':ack['hash']})
        elif p == 'synced':
            move('published')
        return {'id':ident,'phase':self.store.get(ident)['phase']}

    def run(self, ident, max_steps=12):
        for _ in range(max_steps):
            result=self.advance(ident)
            if result.get('pending') or result['phase'] in {'published','rejected','failed'}:
                return result
        raise RuntimeErrorState('Step budget exceeded')

    def visible(self, ident):
        t=self.store.get(ident)
        if t['phase']!='published':
            return None
        return next(h['payload']['draft']['text'] for h in reversed(t['history']) if h['phase']=='draft_received')
