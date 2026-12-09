"""Edward Director: local controller, read-only status, rollback rehearsal,
Astra protocol probe, durable local diagnostic journal. No canonical writes.
Python 3.12; psycopg[binary] 3.2.13. Database password is prompted, not saved.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import sqlite3
import time
import uuid
from pathlib import Path

VERSION = '0.25.0'
ROOT = Path(os.environ.get('EDWARD_ROOT', r'C:\EdwardDirector'))
WORLD = 'rehearsal_live294'
HOST = 'aws-0-eu-central-1.pooler.supabase.com'
USER = 'postgres.kerayvtrdpnxkxkgimkx'


def as_json(value):
    return json.dumps(value, ensure_ascii=False, default=str)


def journal(kind, payload):
    ROOT.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(ROOT / 'director.sqlite3') as db:
        db.execute('CREATE TABLE IF NOT EXISTS diagnostics (id TEXT PRIMARY KEY, created REAL NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL)')
        db.execute('INSERT INTO diagnostics VALUES (?, ?, ?, ?)', (uuid.uuid4().hex, time.time(), kind, as_json(payload)))


def bridge_state():
    path = ROOT / 'bridge' / 'ready.json'
    try:
        value = json.loads(path.read_text(encoding='utf-8-sig'))
        age = round(time.time() - float(value['time']), 1)
        return {'status': value.get('status'), 'version': value.get('version'), 'pid': value.get('pid'), 'heartbeat_age_seconds': age, 'fresh': 0 <= age < 15}
    except (OSError, ValueError, KeyError, TypeError):
        return {'status': 'not_ready', 'fresh': False}


def connect():
    import psycopg
    password = getpass.getpass('Supabase database password: ')
    # TLS encrypts traffic. Set EDWARD_SSLROOTCERT to a trusted Supabase CA
    # before persistent use to enforce certificate/hostname verification.
    ca = os.environ.get('EDWARD_SSLROOTCERT')
    tls = {'sslmode': 'verify-full', 'sslrootcert': ca} if ca else {'sslmode': 'require'}
    return psycopg.connect(host=HOST, port=5432, dbname='postgres', user=USER,
                           password=password, connect_timeout=10, **tls)


def db_status(conn):
    result = conn.execute('SELECT engine.live_story_status(%s)', (WORLD,)).fetchone()
    if not result or not isinstance(result[0], dict):
        raise RuntimeError('World not found')
    return result[0]


def compact(s):
    return {'world': s['world']['id'], 'revision': s['world']['revision'], 'minute': s['world']['minute'],
            'scene': s['runtime']['source_scene'], 'status': s['runtime']['status'],
            'actors': s['actor_count'], 'motives': s['motive_count'], 'factions': s['factions'],
            'psych_profiles': s['psych_profiles'], 'active_numeric_npcs': s['generated_npcs'],
            'agenda_enabled': s['agenda_enabled'], 'personality_learning': s['personality_learning']}


def doctor():
    with connect() as conn:
        conn.execute('SET TRANSACTION READ ONLY')
        result = {'director': VERSION, 'database': compact(db_status(conn)), 'astra': bridge_state(), 'sqlite': sqlite3.sqlite_version}
        conn.rollback()
    journal('doctor', result)
    return result


def rehearsal(minutes):
    if not 1 <= minutes <= 1440:
        raise ValueError('Rehearsal duration must be 1..1440 minutes')
    with connect() as conn:
        try:
            conn.execute("SET LOCAL statement_timeout = '60s'")
            conn.execute("SET LOCAL lock_timeout = '5s'")
            before = db_status(conn)
            if before['runtime']['status'] != 'await_player' or before['world']['mode'] != 'sandbox':
                raise RuntimeError('World is not at a safe checkpoint; rehearsal refused')
            request = 'local-rehearsal-' + uuid.uuid4().hex
            opened = conn.execute('SELECT engine.live_story_open_turn(%s,%s,%s,%s)',
                (WORLD, request, before['world']['revision'], 'Technical rollback rehearsal. Not a canonical player action.')).fetchone()[0]
            if opened.get('status') != 'turn_open':
                raise RuntimeError('Could not open rehearsal')
            tick = conn.execute('SELECT engine.live_story_advance(%s,%s,%s)', (WORLD, request, minutes)).fetchone()[0]
            during = db_status(conn)
        finally:
            conn.rollback()  # No scene, event or time from this test is committed.
        conn.execute('SET TRANSACTION READ ONLY')
        after = db_status(conn)
        conn.rollback()
    unchanged = all(before['world'][k] == after['world'][k] for k in ('revision','minute')) and before['runtime'] == after['runtime']
    result = {'mode': 'ROLLBACK_REHEARSAL', 'before': compact(before), 'during': compact(during),
              'after': compact(after), 'checkpoint_unchanged': unchanged,
              'tick_result_type': type(tick).__name__,
              'tick_result_fields': sorted(tick.keys()) if isinstance(tick, dict) else []}
    journal('rehearsal', result)
    if not unchanged:
        raise RuntimeError('Checkpoint differs; stop and inspect concurrent changes')
    return result


def bridge_probe():
    # Synthetic test only: no private canon, credentials, or DB tools in prompt.
    state = bridge_state()
    if not state.get('fresh') or state.get('status') != 'ready':
        raise RuntimeError('Astra bridge not ready; check Astra plugin')
    root = ROOT / 'bridge'
    request = 'director-probe-' + uuid.uuid4().hex
    prompt = ('Return only a JSON object with exactly two fields: "kind": "narrative_probe", '
              '"text": a fictional Russian dialogue of 3-5 sentences between a tired guard and an old friend. '
              'Return the text directly, not a document or a report. Do not use any tools, files or computer actions. '
              'Do not continue any other conversation. This is a standalone test.')
    tmp = root / (request + '.tmp')
    tmp.write_text(as_json({'id': request, 'prompt': prompt}), encoding='utf-8')
    os.replace(tmp, root / 'inbox' / (request + '.json'))
    output = root / 'outbox' / (request + '.json')
    start = time.monotonic()
    while not output.exists() and time.monotonic() - start < 200:
        time.sleep(0.5)
    if not output.exists():
        result = {'id': request, 'status': 'timeout', 'accepted': False, 'retry': 'manual inspection only'}
    else:
        response = json.loads(output.read_text(encoding='utf-8-sig'))
        result = {'id': request, 'status': response.get('status'), 'elapsed_seconds': response.get('elapsed_seconds'), 'accepted': False}
        try:
            if response.get('id') != request or response.get('status') != 'success':
                raise ValueError('Bridge response failed')
            raw = response['text'].strip()
            if raw.startswith('```json\n') and raw.endswith('\n```'):
                raw = raw[8:-4]
            payload = json.loads(raw)
            if not isinstance(payload, dict) or set(payload) != {'kind','text'} or payload['kind'] != 'narrative_probe' or not isinstance(payload['text'],str) or not payload['text'].strip():
                raise ValueError('Unexpected response schema')
            result.update(accepted=True, text=payload['text'])
        except (ValueError, KeyError, TypeError):
            result['reason'] = 'Invalid structured narrative; rejected'
            result['response_preview'] = str(response.get('text', response.get('error', '')))[:500]
    journal('bridge_probe', result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('doctor')
    p = sub.add_parser('external-dialogue-rehearsal')
    p.add_argument('--model', required=True)
    p.add_argument('--embedding-model', required=True)
    p.add_argument('--timeout', type=int, default=600)
    p.add_argument('--turns', type=int, default=4)
    p = sub.add_parser('concordia-dialogue')
    p.add_argument('--input', required=True, help='Synthetic private dialogue JSON only')
    p.add_argument('--model', required=True)
    p.add_argument('--embedding-model', required=True)
    p.add_argument('--timeout', type=int, default=600)
    p = sub.add_parser('concordia-round')
    p.add_argument('--input', required=True, help='Synthetic actor context JSON only')
    p.add_argument('--model', required=True)
    p.add_argument('--embedding-model', required=True)
    p.add_argument('--timeout', type=int, default=600)
    p = sub.add_parser('rehearsal')
    p.add_argument('--minutes', type=int, default=60)
    sub.add_parser('probe')
    p = sub.add_parser('context-rehearsal')
    p.add_argument('--minutes', type=int, default=1)
    p.add_argument('--session', default='rehearsal')
    p = sub.add_parser('transport-probe')
    p.add_argument('--request', default=None)
    p = sub.add_parser('agent-rehearsal')
    p.add_argument('--actor', required=True)
    p = sub.add_parser('runtime-rehearsal')
    p.add_argument('--request', default=None)
    p = sub.add_parser('astra-rehearsal')
    p.add_argument('--request', required=True)
    p = sub.add_parser('dialogue-rehearsal')
    p.add_argument('--first', required=True)
    p.add_argument('--second', required=True)
    p = sub.add_parser('archive-rehearsal')
    p.add_argument('--request', required=True)
    p.add_argument('--origin', choices=['fixture','astra'], default='fixture')
    p.add_argument('--send-to-notion-stage', action='store_true')
    sub.add_parser('memory-audit')
    sub.add_parser('world-audit')
    p = sub.add_parser('world-rehearsal')
    p.add_argument('--minutes', type=int, default=1440)
    p.add_argument('--project', default=None, help='Private rollback-only personal project JSON')
    p = sub.add_parser('integration-check')
    p.add_argument('--request', required=True)
    p.add_argument('--astra', action='store_true')
    p.add_argument('--notion-read', action='store_true')
    p = sub.add_parser('reading-rehearsal')
    p.add_argument('--request', required=True)
    p = sub.add_parser('context-probe')
    p.add_argument('--request', required=True)
    p = sub.add_parser('scene-pipeline')
    p.add_argument('--request', required=True)
    p = sub.add_parser('npc-rehearsal')
    p.add_argument('--request', required=True)
    p = sub.add_parser('npc-episode')
    p.add_argument('--request', required=True)
    sub.add_parser('agenda-audit')
    sub.add_parser('agenda-rehearsal')
    sub.add_parser('canon-opportunity-audit')
    p = sub.add_parser('canon-plan-rehearsal')
    p.add_argument('--rules', required=True)
    p.add_argument('--minutes', type=int, default=30)
    sub.add_parser('director-preflight')
    p = sub.add_parser('director-rehearsal')
    p.add_argument('--request', required=True)
    a = parser.parse_args()
    try:
        if a.command == 'external-dialogue-rehearsal':
            from integrations.native_dialogue_rehearsal import rehearsal as native_dialogue_rehearsal
            with connect() as conn:
                result = native_dialogue_rehearsal(conn, ROOT, WORLD, model=a.model,
                                                   embedding_model=a.embedding_model,
                                                   timeout=a.timeout, turns=a.turns)
        elif a.command == 'concordia-dialogue':
            from integrations.external_process import invoke_concordia_dialogue
            path = Path(a.input)
            if path.stat().st_size > 1000000:
                raise ValueError('Dialogue input too large')
            context = json.loads(path.read_text(encoding='utf-8-sig'))
            result = invoke_concordia_dialogue(ROOT, context, model=a.model,
                                               embedding_model=a.embedding_model, timeout=a.timeout)
        elif a.command == 'concordia-round':
            from integrations.external_process import invoke_concordia
            path = Path(a.input)
            if path.stat().st_size > 1000000:
                raise ValueError('Actor round input too large')
            contexts = json.loads(path.read_text(encoding='utf-8-sig'))
            result = invoke_concordia(ROOT, contexts, model=a.model,
                                      embedding_model=a.embedding_model, timeout=a.timeout)
            # Do not put actor thoughts or private memory into the generic journal.
        elif a.command == 'director-preflight':
            from integrations.postgres_director_intake import director_preflight
            with connect() as conn:
                conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
                try:
                    result=director_preflight(conn,WORLD)
                finally:
                    conn.rollback()
            journal(a.command,result)
        elif a.command == 'director-rehearsal':
            from providers.astra.client import AstraClient
            from providers.astra.director_rehearsal import rehearsal as director_rehearsal
            if not bridge_state().get('fresh'):
                print('Warning: Astra bridge heartbeat not fresh',flush=True)
            result=director_rehearsal(AstraClient(ROOT/'bridge'),a.request)
            journal(a.command,result)
        elif a.command == 'canon-plan-rehearsal':
            from integrations.postgres_rule_plan import rehearse_rules
            path=Path(a.rules)
            if path.stat().st_size>512000:
                raise ValueError('Rule file too large')
            config=json.loads(path.read_text(encoding='utf-8-sig'))
            with connect() as conn:
                result=rehearse_rules(conn,WORLD,config,a.minutes)
            journal(a.command,result)
        elif a.command == 'canon-opportunity-audit':
            from integrations.postgres_canon_opportunities import canon_opportunity_audit
            with connect() as conn:
                conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
                try:
                    result=canon_opportunity_audit(conn,WORLD)
                finally:
                    conn.rollback()
            journal(a.command,result)
        elif a.command in ('agenda-audit','agenda-rehearsal'):
            from integrations.postgres_agenda import audit_agendas,rehearse_local_agendas
            with connect() as conn:
                if a.command=='agenda-audit':
                    conn.execute('SET TRANSACTION READ ONLY')
                    try:
                        result=audit_agendas(conn,WORLD)
                    finally:
                        conn.rollback()
                else:
                    result=rehearse_local_agendas(conn,WORLD)
            journal(a.command,result)
        elif a.command == 'npc-episode':
            from providers.astra.client import AstraClient
            from providers.astra.npc_episode import episode
            if not bridge_state().get('fresh'):
                print('Warning: Astra bridge heartbeat not fresh',flush=True)
            result=episode(AstraClient(ROOT/'bridge'),ROOT,a.request)
            journal(a.command,result)
        elif a.command == 'npc-rehearsal':
            from providers.astra.client import AstraClient
            from providers.astra.npc_rehearsal import rehearsal as npc_rehearsal
            if not bridge_state().get('fresh'):
                print('Warning: Astra bridge heartbeat not fresh',flush=True)
            result=npc_rehearsal(AstraClient(ROOT/'bridge'),ROOT,a.request)
            journal(a.command,result)
        elif a.command == 'scene-pipeline':
            from providers.astra.client import AstraClient
            from providers.astra.scene_pipeline import scene_pipeline
            if not bridge_state().get('fresh'):
                print('Warning: Astra bridge heartbeat not fresh',flush=True)
            result=scene_pipeline(AstraClient(ROOT/'bridge'),ROOT,a.request)
            journal(a.command,result)
        elif a.command in ('reading-rehearsal','context-probe'):
            from providers.astra.client import AstraClient
            from providers.astra.reading import reading_rehearsal
            from providers.astra.isolation import probe_context
            if not bridge_state().get('fresh'):
                print('Warning: Astra bridge heartbeat not fresh',flush=True)
            client=AstraClient(ROOT/'bridge')
            if a.command=='reading-rehearsal':
                result=reading_rehearsal(client,a.request)
            else:
                result=probe_context(client,ROOT,a.request)
            journal(a.command,result)
        elif a.command == 'integration-check':
            from core.integration_check import integration_check
            notion_http = None
            if a.notion_read:
                from integrations.notion_stage import NotionHTTP
                notion_http = NotionHTTP(getpass.getpass('Notion integration token (local): '))
            if a.astra and not bridge_state().get('fresh'):
                print('Warning: Astra bridge heartbeat not fresh; pending requests may require Astra to be running.',flush=True)
            print('Integration request:',a.request,flush=True)
            with connect() as conn:
                result = integration_check(ROOT,conn,WORLD,a.request,use_astra=a.astra,notion_http=notion_http)
            journal('integration_check',result)
        elif a.command in ('world-audit','world-rehearsal'):
            from integrations.postgres_autonomy import audit,rehearse
            with connect() as conn:
                if a.command == 'world-audit':
                    conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
                    result = audit(conn,WORLD)
                    conn.rollback()
                else:
                    plan=None
                    if a.project:
                        path=Path(a.project)
                        if path.stat().st_size>128000:
                            raise ValueError('Project file too large')
                        plan=json.loads(path.read_text(encoding='utf-8-sig'))
                    result = rehearse(conn,WORLD,a.minutes,project_plan=plan)
            journal(a.command,result)
        elif a.command == 'memory-audit':
            from integrations.postgres_continuity import memory_audit
            with connect() as conn:
                conn.execute('SET TRANSACTION READ ONLY')
                result = memory_audit(conn,WORLD)
                conn.rollback()
            journal('memory_audit', result)
        elif a.command == 'archive-rehearsal':
            from core.archive import make_envelope, ArchiveOutbox, RELATION_FIELDS, DELTA_FIELDS
            from core.turns import TurnStore
            root = ROOT / ('astra-rehearsal' if a.origin == 'astra' else 'synthetic-rehearsal')
            turn = TurnStore(root / 'turns.sqlite3').get(a.request)
            if turn['world'] != 'synthetic-demo' or turn['mode'] != 'rehearsal' or turn['phase'] != 'published':
                raise RuntimeError('Only a published synthetic rehearsal may be staged')
            history = {h['phase']:h['payload'] for h in turn['history']}
            draft = history['draft_received']['draft']
            receipt = history['committed']['receipt_data']
            if receipt.get('synthetic') is not True:
                raise RuntimeError('Synthetic receipt required')
            from core.turns import digest
            if receipt.get('draft_hash') != digest(draft):
                raise RuntimeError('Committed draft hash mismatch')
            previous = 'synthetic-previous-'+str(turn['revision'])
            envelope = make_envelope({
                'world':'synthetic-demo','receipt':receipt['id'],'previous_source':previous,
                'previous_scene':turn['revision'],'scene_number':turn['revision']+1,
                'title':'Synthetic bridge rehearsal','world_date':'Synthetic day','location':'Synthetic bridge',
                'prose':draft['text'],'endpoint':draft['endpoint'],'event_ids':draft['event_ids'],
                'relations':{k:[previous] if k=='predecessors' else [] for k in RELATION_FIELDS},
                'deltas':{k:[] for k in DELTA_FIELDS}})
            box=ArchiveOutbox(root/'archive-outbox.sqlite3')
            box.enqueue(envelope)
            result={'mode':'SYNTHETIC_ARCHIVE','archive_key':envelope['key'],'envelope_hash':envelope['hash'],
                    'state':box.state(envelope['key'])['state'],'canonical_ack_allowed':False}
            if a.send_to_notion_stage:
                from integrations.notion_stage import NotionHTTP, NotionStage
                source = os.environ.get('EDWARD_NOTION_STAGE_SOURCE')
                if not source:
                    raise RuntimeError('Configure a separate staging data source first')
                token = getpass.getpass('Notion staging integration token: ')
                transport = NotionStage(NotionHTTP(token),source)
                result.update(box.deliver(envelope,transport))
        elif a.command == 'dialogue-rehearsal':
            from integrations.postgres_dialogues import dialogue_rehearsal
            with connect() as conn:
                result = dialogue_rehearsal(conn, WORLD, a.first, a.second)
            journal('dialogue_rehearsal', result)
        elif a.command in ('runtime-rehearsal','astra-rehearsal'):
            from core.runtime import TurnRuntime
            from core.synthetic import SyntheticWorld, FixtureProvider, FixtureReviewer, SyntheticArchive
            from core.turns import TurnStore
            use_astra = a.command == 'astra-rehearsal'
            root = ROOT / ('astra-rehearsal' if use_astra else 'synthetic-rehearsal')
            store = TurnStore(root / 'turns.sqlite3')
            world = SyntheticWorld(root / 'world.sqlite3')
            if use_astra:
                from providers.astra.client import AstraClient
                from providers.astra.narrative import AstraSceneProvider, AstraSceneReviewer
                client = AstraClient(ROOT / 'bridge')
                provider, reviewer = AstraSceneProvider(client,timeout=45), AstraSceneReviewer(client,timeout=45)
            else:
                provider, reviewer = FixtureProvider(), FixtureReviewer()
            runtime = TurnRuntime(store,world,provider,reviewer,SyntheticArchive(root / 'archive.sqlite3'))
            request = a.request or 'rehearsal-' + uuid.uuid4().hex
            try:
                store.get(request)
            except KeyError:
                runtime.begin('synthetic-demo',world.revision(),'I approach the bridge',request)
            print('Request:', request, flush=True)
            result = runtime.run(request)
            result.update(mode='SYNTHETIC_ASTRA' if use_astra else 'SYNTHETIC_ONLY',world_revision=world.revision(),text=runtime.visible(request),accepted=result['phase']=='published')
            if result.get('pending'):
                result['resume'] = 'Rerun the same command with --request ' + request
        elif a.command == 'transport-probe':
            from providers.astra.client import AstraClient, ProviderPending
            client = AstraClient(ROOT / 'bridge')
            request = a.request or 'transport-' + uuid.uuid4().hex
            prompt = ('Standalone fictional test. Return exactly JSON {"kind":"transport_probe","text":"..."} '
                      'with a short Russian dialogue between two fictional friends. No files or tools.')
            if client.status(request) == 'new' and not bridge_state().get('fresh'):
                raise RuntimeError('Astra bridge not ready')
            print('Request:', request, flush=True)
            client.submit(request, prompt, scope='synthetic')
            try:
                payload = client.json_result(request)
            except ProviderPending:
                print('Pending; rerun transport-probe --request ' + request)
                return 2
            accepted = (set(payload) == {'kind','text'} and payload['kind'] == 'transport_probe'
                        and isinstance(payload['text'],str) and bool(payload['text'].strip()))
            result = {'id':request,'accepted':accepted,'mode':'SYNTHETIC_ONLY'}
            journal('transport_probe', result)
        elif a.command == 'agent-rehearsal':
            from integrations.postgres_agents import proposal_rehearsal
            with connect() as conn:
                result = proposal_rehearsal(conn, WORLD, a.actor)
            journal('agent_rehearsal', result)
        elif a.command == 'context-rehearsal':
            from integrations.postgres_context import prepare_rehearsal
            with connect() as conn:
                result = prepare_rehearsal(conn, WORLD, a.session, a.minutes)
            journal('context_rehearsal', result)
        else:
            result = doctor() if a.command == 'doctor' else rehearsal(a.minutes) if a.command == 'rehearsal' else bridge_probe()
        print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
        return 0 if result.get('accepted', True) else 2
    except Exception as exc:
        # Never output a connection string or credential.
        print(f'ERROR: {type(exc).__name__}: {exc}')
        return 1

if __name__ == '__main__':
    raise SystemExit(main())
