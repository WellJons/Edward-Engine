"""Notion API staging adapter, deliberately incompatible with the canon database.

Requires a separately shared data source with title property "Archive key" and
rich text property "Envelope SHA256", and no other user properties. The token is
supplied by the local caller, not written to the journal. API 2026-12-01.
"""
from __future__ import annotations

import json
import re
import ssl
import time
import urllib.request
import urllib.parse
import urllib.error
import uuid
from core.archive import ArchiveError, ArchivePending, verify_envelope
from core.turns import canonical_json

VERSION='2026-12-01'
BASE='https://api.notion.com/v1'
KEY='Archive key'
HASH='Envelope SHA256'


def uuid_id(value):
    try:
        return str(uuid.UUID(value))
    except (ValueError,TypeError,AttributeError) as exc:
        raise ArchiveError('Invalid Notion ID') from exc


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


class NotionHTTP:
    def __init__(self,token,*,timeout=35,deadline=None):
        if not isinstance(token,str) or not re.fullmatch(r'[A-Za-z0-9_-]+',token):
            raise ArchiveError('Invalid Notion integration token')
        self.token=token
        self.timeout=timeout
        self.deadline=deadline
        self.opener=urllib.request.build_opener(NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))

    def call(self,method,path,body=None):
        if not path.startswith('/') or path.startswith('//') or '..' in path:
            raise ArchiveError('Invalid API path')
        raw=None if body is None else canonical_json(body).encode('utf-8')
        if raw is not None and len(raw)>400000:
            raise ArchiveError('Notion request exceeds staging budget')
        req=urllib.request.Request(BASE+path,data=raw,method=method,headers={
            'Authorization':'Bearer '+self.token,'Notion-Version':VERSION,'Content-Type':'application/json'})
        timeout=self.timeout
        if self.deadline is not None:
            timeout=min(timeout,self.deadline-time.monotonic())
            if timeout<=0:raise ArchivePending("Optional Notion lookup time budget exhausted")
        try:
            with self.opener.open(req,timeout=timeout) as res:
                data=res.read(2_000_001)
            if len(data)>2_000_000:
                raise ArchiveError('Notion response exceeds budget')
            result=json.loads(data)
            if not isinstance(result,dict):
                raise ArchiveError('Invalid Notion response')
            return result
        except urllib.error.HTTPError as exc:
            # Never include remote response bodies or request headers in logs.
            raise ArchiveError('Notion HTTP '+str(exc.code)) from None
        except (OSError,ValueError) as exc:
            raise ArchivePending('Notion result uncertain or unavailable') from None


def rich(text):
    return [{'type':'text','text':{'content':text[i:i+1800]}} for i in range(0,len(text),1800)]


def plain(parts):
    if not isinstance(parts,list):
        raise ArchiveError('Malformed Notion rich text')
    out=[]
    for p in parts:
        if not isinstance(p,dict) or p.get('type')!='text' or not isinstance(p.get('text',{}).get('content'),str):
            raise ArchiveError('Unexpected Notion rich text type')
        out.append(p['text']['content'])
    return ''.join(out)


class NotionStage:
    staging_only=True
    def __init__(self,http,source_id):
        self.http=http
        self.source=uuid_id(source_id)
        schema=http.call('GET','/data_sources/'+self.source)
        props=schema.get('properties')
        if not isinstance(props,dict) or set(props)!={KEY,HASH} or props[KEY].get('type')!='title' or props[HASH].get('type')!='rich_text':
            raise ArchiveError('Not an isolated staging schema; write refused')

    def find(self,key):
        page=self.http.call('POST','/data_sources/'+self.source+'/query',{
            'filter':{'property':KEY,'title':{'equals':key}},'page_size':2})
        if page.get('has_more') or not isinstance(page.get('results'),list):
            raise ArchiveError('Ambiguous staging lookup')
        return [uuid_id(p['id']) for p in page['results']]

    def create(self,envelope):
        verify_envelope(envelope)
        encoded=canonical_json(envelope)
        # A readable prose block plus the exact machine envelope. No Markdown
        # interpretation, templates, append operations or partial page updates.
        chunks=rich(encoded)
        prose=rich(envelope['payload']['prose'])
        if len(chunks)>100 or len(prose)>100:
            raise ArchiveError('Staging page exceeds rich-text item budget')
        body={'parent':{'type':'data_source_id','data_source_id':self.source},
              'properties':{KEY:{'title':rich(envelope['key'])},HASH:{'rich_text':rich(envelope['hash'])}},
              'content':[
                  {'object':'block','type':'paragraph','paragraph':{'rich_text':prose}},
                  {'object':'block','type':'code','code':{'language':'json','rich_text':chunks}}
              ]}
        created=self.http.call('POST','/pages',body)
        return uuid_id(created.get('id'))

    def read(self,ident):
        ident=uuid_id(ident)
        page=self.http.call('GET','/pages/'+ident)
        if page.get('archived') or page.get('is_archived') or page.get('in_trash') or page.get('parent',{}).get('data_source_id')!=self.source:
            raise ArchiveError('Wrong or archived staging page')
        props=page['properties']
        key=plain(props[KEY]['title'])
        h=plain(props[HASH]['rich_text'])
        children=self.http.call('GET','/blocks/'+ident+'/children?page_size=100')
        blocks=children.get('results')
        if children.get('has_more') or not isinstance(blocks,list) or len(blocks)!=2:
            raise ArchiveError('Unexpected staging page structure')
        if [b.get('type') for b in blocks]!=['paragraph','code'] or any(b.get('has_children') for b in blocks):
            raise ArchiveError('Unexpected staging page blocks')
        try:
            envelope=json.loads(plain(blocks[1]['code']['rich_text']))
        except ValueError as exc:
            raise ArchiveError('Invalid archived JSON') from exc
        verify_envelope(envelope)
        if envelope['key']!=key or envelope['hash']!=h or plain(blocks[0]['paragraph']['rich_text'])!=envelope['payload']['prose']:
            raise ArchiveError('Notion page verification mismatch')
        return envelope
