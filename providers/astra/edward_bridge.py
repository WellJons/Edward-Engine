"""Local, sequential Astra generation bridge for Edward Director.
No database writes, external listeners, or automatic retries.
"""
import asyncio
import json
import os
import re
import time
import uuid
from pathlib import Path
from astra_plugin_sdk import Plugin

ROOT = Path(r'C:\EdwardDirector')
QUEUE = ROOT / 'bridge'
INBOX = QUEUE / 'inbox'
WORK = QUEUE / 'processing'
OUTBOX = QUEUE / 'outbox'
READY = QUEUE / 'ready.json'
ID_RE = re.compile(r'[A-Za-z0-9_-]{1,80}\Z')


def atomic_json(path, value):
    tmp = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        tmp.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


class EdwardChronicles(Plugin):
    async def on_language_changed(self, language):
        self.start_bridge()

    async def on_config_changed(self, config):
        self.start_bridge()

    def start_bridge(self):
        task = getattr(self, 'bridge_task', None)
        if task is not None and not task.done():
            return
        if task is not None and not task.cancelled():
            task.exception()
        for folder in (INBOX, WORK, OUTBOX):
            folder.mkdir(parents=True, exist_ok=True)
        self.bridge_error = None
        self.active_request = None
        self.bridge_task = asyncio.create_task(self.bridge_loop())

    def heartbeat(self):
        record = {'status': 'error' if self.bridge_error else 'ready',
                  'version': '0.2.0', 'pid': os.getpid(), 'time': time.time(),
                  'busy': self.active_request is not None}
        if self.bridge_error:
            record['error'] = self.bridge_error
        atomic_json(READY, record)

    async def bridge_loop(self):
        # The heartbeat must continue while the sequential provider stream is
        # awaiting tokens. A failed queue task is supervised independently.
        # Never replay a claimed request: its remote outcome may be unknown.
        worker = None
        try:
            while True:
                if worker is None or worker.done():
                    if worker is not None and not worker.cancelled():
                        worker.exception()
                    self.active_request = None
                    worker = asyncio.create_task(self.queue_loop())
                try:
                    self.heartbeat()
                except OSError:
                    # Windows readers may briefly lock a file. Try the next
                    # pulse; a transient replacement error must not kill work.
                    pass
                await asyncio.sleep(1)
        finally:
            if worker is not None:
                worker.cancel()
                await asyncio.gather(worker, return_exceptions=True)

    async def queue_loop(self):
        while True:
            try:
                self.bridge_error = None
                for request in sorted(INBOX.glob('*.json')):
                    if ID_RE.fullmatch(request.stem):
                        self.active_request = request.stem
                        try:
                            await self.process_request(request)
                        finally:
                            self.active_request = None
            except Exception as exc:
                self.bridge_error = f'{type(exc).__name__}: {exc}'[:1000]
            await asyncio.sleep(1)

    async def process_request(self, request):
        request_id = request.stem
        claimed = WORK / request.name
        result = OUTBOX / request.name
        if result.exists():
            request.unlink(missing_ok=True)
            return
        # An interrupted in-flight request is not automatically replayed.
        if claimed.exists():
            return
        try:
            request.rename(claimed)
        except FileNotFoundError:
            return
        start = time.monotonic()
        payload = {'id': request_id, 'status': 'error'}
        try:
            if claimed.stat().st_size > 512_000:
                raise ValueError('Request file exceeds size limit')
            data = json.loads(claimed.read_text(encoding='utf-8-sig'))
            if not isinstance(data, dict) or data.get('id') != request_id:
                raise ValueError('Request id mismatch')
            prompt = data.get('prompt')
            if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 100_000:
                raise ValueError('Invalid prompt')
            answer = await self.generate(prompt)
            payload.update(status='success', text=answer)
        except Exception as exc:
            payload['error'] = f'{type(exc).__name__}: {exc}'[:2000]
        payload['elapsed_seconds'] = round(time.monotonic() - start, 2)
        atomic_json(result, payload)
        claimed.unlink(missing_ok=True)

    async def generate(self, prompt):
        parts = []
        completed = False
        async with asyncio.timeout(180):
            async for chunk in self.host.send_chat_message(prompt, voice_enabled=False):
                kind = chunk.WhichOneof('content')
                if kind == 'text':
                    parts.append(chunk.text)
                elif kind == 'error':
                    raise RuntimeError(str(chunk.error))
                elif kind == 'done':
                    completed = True
                    break
        if not completed:
            raise RuntimeError('Stream ended without done')
        answer = ''.join(parts).strip()
        if not answer:
            raise RuntimeError('Empty answer')
        return answer

    async def on_shutdown(self):
        task = getattr(self, 'bridge_task', None)
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        # A newer plugin instance may have taken ownership during reload.
        try:
            owner = json.loads(READY.read_text(encoding='utf-8-sig'))
            if owner.get('pid') == os.getpid():
                READY.unlink(missing_ok=True)
        except (OSError, ValueError, AttributeError):
            pass


if __name__ == '__main__':
    EdwardChronicles().run()
