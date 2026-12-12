"""Crash-aware client for the existing Astra bridge.

A request ID is immutable. A timeout does not imply failure: inspect or
resume the same ID, never submit it again automatically. The shared Astra
conversation is not an isolated NPC execution environment.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import uuid
from pathlib import Path

ID_RE = re.compile(r'[A-Za-z0-9_-]{1,80}\Z')


class ProviderError(RuntimeError):
    pass


class ProviderPending(ProviderError):
    pass


class AstraClient:
    isolated_context = False

    def __init__(self, bridge_dir, *, allow_shared_narrator=False, allow_shared_director=False):
        self.allow_shared_narrator = allow_shared_narrator is True
        # Explicit opt-in for one fictional-world director, not isolated NPCs.
        self.allow_shared_director = allow_shared_director is True
        self.root = Path(bridge_dir)
        self.requests = self.root / 'requests'

    def _id(self, ident):
        if not isinstance(ident,str) or not ID_RE.fullmatch(ident):
            raise ProviderError('Invalid request ID')
        return ident

    def _path(self, phase, ident):
        return self.root / phase / (self._id(ident) + '.json')

    @staticmethod
    def _read(path):
        return json.loads(path.read_text(encoding='utf-8-sig'))

    def bridge_health(self, max_age_seconds=15):
        """Real Astra plugin heartbeat, not proof of NPC isolation.

        An inbox file alone does not mean Astra is running. The plugin
        writes ready.json each polling pass; stale hearts must not be
        presented as a connected model to the future LAN interface.
        """
        if (type(max_age_seconds) is not int
            or not 1<=max_age_seconds<=300):
            raise ProviderError('Invalid Astra heartbeat freshness bound')
        path=self.root/'ready.json'
        if not path.is_file() or path.is_symlink():
            return {'status':'offline','isolated_context':False}
        try:
            row=self._read(path)
        except (ValueError,OSError) as exc:
            raise ProviderError('Unreadable Astra plugin heartbeat') from exc
        if (not isinstance(row,dict)
            or row.get('status') not in ('ready','error')
            or type(row.get('time')) not in (int,float)
            or type(row.get('pid')) is not int):
            raise ProviderError('Invalid Astra plugin heartbeat')
        age=time.time()-row['time']
        if age < -30 or age > max_age_seconds:
            status='stale'
        else:
            status='connected' if row['status']=='ready' else 'error'
        result={'status':status,'isolated_context':False,
                'protocol_version':row.get('version') if isinstance(row.get('version'),str) else None}
        if status=='connected' and type(row.get('busy')) is bool:
            result['busy']=row['busy']
        return result

    def world_progress(self, request):
        """Counts for one native game request; no prompts, IDs or result text."""
        self._id(request)
        prefix='asw-'+hashlib.sha256(request.encode('utf-8')).hexdigest()[:16]+'-'
        counts={'submitted':0,'complete':0,'processing':0,'queued':0,'uncertain':0}
        for path in self.requests.glob(prefix+'*.json'):
            if not ID_RE.fullmatch(path.stem):continue
            state=self.status(path.stem)
            counts['submitted']+=1
            counts[state if state in ('complete','processing','queued') else 'uncertain']+=1
        return counts

    def status(self, ident):
        self._id(ident)
        if self._path('outbox',ident).exists():
            return 'complete'
        if self._path('processing',ident).exists():
            return 'processing'
        if self._path('inbox',ident).exists():
            return 'queued'
        if self._path('requests',ident).exists():
            return 'uncertain'
        return 'new'

    def submit(self, ident, prompt, *, scope):
        self._id(ident)
        if (scope != 'synthetic' and not (scope == 'story-visible' and self.allow_shared_narrator)
                and not (scope == 'story-director' and self.allow_shared_director)):
            raise ProviderError('Shared provider context: private/canonical requests disabled')
        if not isinstance(prompt,str) or not prompt.strip() or len(prompt)>100000:
            raise ProviderError('Invalid prompt')
        data=json.dumps({'id':ident,'prompt':prompt},ensure_ascii=False).encode('utf-8')
        if len(data)>512000:
            raise ProviderError('Request exceeds bridge byte limit')
        self.requests.mkdir(parents=True,exist_ok=True)
        for folder in ('inbox','processing','outbox'):
            (self.root/folder).mkdir(parents=True,exist_ok=True)
        marker=self._path('requests',ident)
        identity={'id':ident,'prompt_sha256':hashlib.sha256(prompt.encode('utf-8')).hexdigest(),'scope':scope}
        # Existing requests from another client must not be overwritten.
        if not marker.exists() and self.status(ident)!='new':
            raise ProviderError('Unowned request ID')
        try:
            with marker.open('x',encoding='utf-8') as stream:
                json.dump(identity,stream)
                stream.flush()
                os.fsync(stream.fileno())
        except FileExistsError:
            if self._read(marker)!=identity:
                raise ProviderError('Request ID reused with different input')
            state=self.status(ident)
            if state=='uncertain':
                raise ProviderPending('Request interrupted before queue confirmation; manual inspection required')
            return state
        # The marker is written before the queue item. If the process crashes
        # in between, it is intentionally not safe to resubmit automatically.
        temp=self.root/(ident+'.'+uuid.uuid4().hex+'.tmp')
        try:
            with temp.open('xb') as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp,self._path('inbox',ident))
        finally:
            temp.unlink(missing_ok=True)
        return 'queued'

    def result(self, ident, timeout=200):
        self._id(ident)
        if not self._path('requests',ident).exists():
            raise ProviderError('Unknown request')
        end=time.monotonic()+max(0,timeout)
        while True:
            path=self._path('outbox',ident)
            if path.exists():
                response=self._read(path)
                if not isinstance(response,dict) or response.get('id')!=ident:
                    raise ProviderError('Response identity mismatch')
                if response.get('status')!='success':
                    raise ProviderError('Bridge returned failure; no automatic retry')
                text=response.get('text')
                if not isinstance(text,str) or not text.strip():
                    raise ProviderError('Empty response')
                return response
            if time.monotonic()>=end:
                raise ProviderPending('Result not available; resume this same ID')
            time.sleep(0.25)

    def json_result(self, ident, timeout=200):
        response=self.result(ident,timeout)
        raw=response['text'].strip()
        if raw.startswith('\x60\x60\x60json\n') and raw.endswith('\n\x60\x60\x60'):
            raw=raw[8:-4]
        try:
            payload=json.loads(raw)
        except ValueError as exc:
            raise ProviderError('Malformed JSON response') from exc
        if not isinstance(payload,dict):
            raise ProviderError('Expected JSON object')
        return payload
