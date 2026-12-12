import unittest
from unittest.mock import Mock,patch
from integrations.postgres_migration_api import capture_api,query_plan,SCHEMA_SQL,management_query,status_sql
from integrations.postgres_migration_source import BATCH_TABLES,SOURCE_TABLES,GLOBAL_TABLES

class ManagementCaptureTests(unittest.TestCase):
    def setUp(self):
        self.boundary={"world":"runtime","revision":112,"minute":0,"source_scene":294,
            "source_id":"current","source_hash":"hash","endpoint":"Current"}
        self.status={"world":{"id":"runtime","revision":112,"minute":0,"mode":"sandbox"},
            "runtime":{"source_scene":294,"source_id":"current","source_hash":"hash",
                "endpoint":"Current","status":"await_player","active_request":None}}
        self.data={"actors":[{"world":"runtime","id":"ed","controller":"player","alive":True}],
            "canon_character_state":[{"world":"runtime","actor":"ed"}],"canon_claims":[],
            "canon_claim_access":[],"canon_relationship_anchors":[],"canon_index_edges":[],
            "canon_checkpoint":[{"world":"runtime"}],"canon_catalog":[{"world":"canon"}],
            "canon_import_batches":[{"world":"canon","id":"batch"}],
            "worlds":[{"id":"runtime"},{"id":"canon"}]}
        self.columns={k:[{"name":"world","type":"text"}] for k in self.data if k!="worlds"}
        self.columns["worlds"]=[{"name":"id","type":"text"}]
        for k in BATCH_TABLES:self.columns[k]=[{"name":"batch","type":"text"}];self.data[k]=[]
        self.data["canon_source_snapshots"]=[{"source_id":"current","batch":"batch"}]
        for k,field in SOURCE_TABLES.items():self.columns[k]=[{"name":field,"type":"text"}];self.data[k]=[]
        for k in GLOBAL_TABLES:self.columns[k]=[{"name":"id","type":"text"}];self.data[k]=[]
        self.schema=[{"table_name":k,"columns":v} for k,v in sorted(self.columns.items())]
        self.rows=[{"name":k,"n":len(v),"payload":v} for k,v in sorted(self.data.items())]
        self.rows.append({"name":"__status__","n":1,"payload":self.status})

    def test_exact_capture_and_single_data_statement(self):
        query=Mock(side_effect=[self.schema,self.rows,self.schema,[{"status":self.status}]])
        receipt,packet,audit=capture_api(query,expected=self.boundary,canon_world="canon")
        self.assertEqual(audit["actor_count"],1)
        self.assertEqual(packet["boundary"],self.boundary)
        self.assertFalse(packet["canonical_activation_allowed"])
        self.assertEqual(query.call_count,4)
        sql=query.call_args_list[1].args[0]
        self.assertIn("WITH batches AS",sql)
        self.assertIn("jsonb_agg(to_jsonb(x))",sql)
        self.assertIn('FROM engine."actors"',sql)
        self.assertNotIn("live_story_status(",sql)
        self.assertEqual({s["table"] for s in packet["sections"]},set(self.data))

    def test_truncated_or_stale_export_refused(self):
        broken=[r|{"n":99} if r["name"]=="actors" else r for r in self.rows]
        for rows in (broken,self.rows[:-1]):
            with self.assertRaises(ValueError):
                capture_api(Mock(side_effect=[self.schema,rows]),expected=self.boundary,canon_world="canon")
        changed=self.status|{"world":self.status["world"]|{"revision":113}}
        with self.assertRaises(ValueError):
            capture_api(Mock(side_effect=[self.schema,self.rows,self.schema,[{"status":changed}]]),
                expected=self.boundary,canon_world="canon")

    def test_request_targets_read_only_api(self):
        response=Mock()
        response.__enter__=Mock(return_value=response)
        response.__exit__=Mock(return_value=False)
        response.read.return_value=b'[{"n":1}]'
        with patch("integrations.postgres_migration_api.urlopen",return_value=response) as call:
            query=management_query("a"*20,"local-token")
            self.assertEqual(query("SELECT 1 AS n"),[{"n":1}])
        req=call.call_args.args[0]
        self.assertTrue(req.full_url.endswith("/database/query/read-only"))
        self.assertEqual(req.get_method(),"POST")
