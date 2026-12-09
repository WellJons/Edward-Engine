import copy
import unittest
from integrations.notion_stage import NotionStage, KEY, HASH
from core.archive import ArchiveError, make_envelope, RELATION_FIELDS, DELTA_FIELDS

SOURCE='11111111-1111-4111-8111-111111111111'
PAGE='22222222-2222-4222-8222-222222222222'


def fixture():
    return make_envelope({'world':'synthetic','receipt':'receipt','previous_source':'prev',
       'previous_scene':1,'scene_number':2,'title':'Warning','world_date':'Day 1','location':'Bridge',
       'prose':'Смотритель предупреждает путника.\n— Мост повреждён.',
       'endpoint':'Он ждёт решения.','event_ids':[1],
       'relations':{k:['prev'] if k=='predecessors' else [] for k in RELATION_FIELDS},
       'deltas':{k:[] for k in DELTA_FIELDS}})


class FakeHTTP:
    def __init__(self):
        self.schema={KEY:{'type':'title'},HASH:{'type':'rich_text'}}
        self.body=None
    def call(self,method,path,body=None):
        if path=='/data_sources/'+SOURCE:
            return {'properties':self.schema}
        if path.endswith('/query'):
            return {'results':[{'id':PAGE}] if self.body else [],'has_more':False}
        if method=='POST' and path=='/pages':
            self.body=copy.deepcopy(body)
            return {'id':PAGE}
        if path=='/pages/'+PAGE:
            return {'parent':self.body['parent'],'properties':self.body['properties']}
        if path.startswith('/blocks/'+PAGE+'/children'):
            return {'results':self.body['content'],'has_more':False}
        raise AssertionError(path)


class NotionStageTests(unittest.TestCase):
    def test_roundtrip(self):
        http=FakeHTTP()
        stage=NotionStage(http,SOURCE)
        e=fixture()
        self.assertEqual([],stage.find(e['key']))
        self.assertEqual(PAGE,stage.create(e))
        self.assertEqual([PAGE],stage.find(e['key']))
        self.assertEqual(e,stage.read(PAGE))
    def test_wrong_schema(self):
        http=FakeHTTP()
        http.schema['Сцена']={'type':'title'}
        with self.assertRaises(ArchiveError):
            NotionStage(http,SOURCE)
        self.assertIsNone(http.body)
    def test_changed_prose(self):
        http=FakeHTTP()
        stage=NotionStage(http,SOURCE)
        stage.create(fixture())
        http.body['content'][0]['paragraph']['rich_text'][0]['text']['content']='Changed'
        with self.assertRaises(ArchiveError):
            stage.read(PAGE)
    def test_changed_hash(self):
        http=FakeHTTP()
        stage=NotionStage(http,SOURCE)
        stage.create(fixture())
        http.body['properties'][HASH]['rich_text'][0]['text']['content']='Changed'
        with self.assertRaises(ArchiveError):
            stage.read(PAGE)
