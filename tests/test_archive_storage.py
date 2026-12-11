"""Lossless archive storage, independently from native simulation."""
import copy
import json
import sqlite3
import unittest
from local_web.archive_storage import DDL,pack,unpack,encode,hash_text,source,audit_index
from core.turns import digest

def turn(i):
    def event(n,kind,text):
        return {"id":n,"kind":kind,"actor":"Hero","location_id":"gate",
                "clock":str(i),"tick":i,"text":text}
    p={"scope":"synthetic","run_id":"integration-test-storage","viewer":"Hero",
        "minute":i*5,"revision":i,
        "action":event(2*i-1,"player_action","Chosen action "+str(i)),
        "consequences":[event(2*i,"scene_resolution","Reviewed event "+str(i))]}
    return {"packet":p,"hash":digest(p)}

def bundle(i):
    world={"packet":{"private_state":"world "+str(i),"data":"x"*10000},"sha256":str(i)}
    return {"candidate":{"packet":{"world":world}},"pair":{"packet":{"world":world,
        "turns":[turn(n) for n in range(1,i+1)],
        "native_scene":{"history":[{"id":n,"message":"history "+str(n)} for n in range(1,i+1)]}}}}

class ArchiveStorageTests(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(":memory:")
        self.c.row_factory=sqlite3.Row
        self.c.execute("PRAGMA foreign_keys=ON")
        self.c.executescript(DDL)
    def tearDown(self):self.c.close()
    def test_lossless_history_dedup_and_legacy_compatibility(self):
        raw=encode(bundle(1));h=hash_text(raw)
        self.assertEqual(unpack(self.c,raw,h),bundle(1))
        first=pack(self.c,raw,h)
        self.assertEqual(unpack(self.c,first,h),bundle(1))
        raw2=encode(bundle(2));h2=hash_text(raw2)
        second=pack(self.c,raw2,h2)
        self.assertEqual(unpack(self.c,second,h2),bundle(2))
        self.assertEqual(unpack(self.c,first,h),bundle(1))
        self.assertLess(len(second),len(raw2))
        stats=audit_index(self.c)
        self.assertEqual(stats["indexed_turns"],2)
        self.assertEqual(stats["indexed_events"],4)
        self.assertEqual(stats["objects"],6)
        self.assertEqual(source(self.c,2)["entry"],turn(1)["packet"]["consequences"][0])
        self.assertIsNone(source(self.c,5))
    def test_corruption_and_wrong_digest_fail_closed(self):
        raw=encode(bundle(1));h=hash_text(raw)
        packed=pack(self.c,raw,h)
        with self.assertRaises(ValueError):unpack(self.c,packed,"0"*64)
        self.c.execute("UPDATE native_archive_events SET actor='Stranger' WHERE entry_id=2")
        with self.assertRaises(ValueError):source(self.c,2)
        with self.assertRaises(ValueError):audit_index(self.c)
        manifest=json.loads(packed)
        self.c.execute("UPDATE native_archive_objects SET body='{}' WHERE hash=?",(manifest["world"],))
        with self.assertRaises(ValueError):unpack(self.c,packed,h)
    def test_conflicting_prefix_does_not_replace_old_turn(self):
        raw=encode(bundle(1));h=hash_text(raw)
        packed=pack(self.c,raw,h);self.c.commit()
        changed=bundle(2)
        t=changed["pair"]["packet"]["turns"][0]
        t["packet"]["action"]["text"]="Changed past"
        t["hash"]=digest(t["packet"])
        raw2=encode(changed)
        with self.assertRaises(ValueError):
            with self.c:pack(self.c,raw2,hash_text(raw2))
        self.assertEqual(unpack(self.c,packed,h),bundle(1))
        self.assertEqual(audit_index(self.c)["indexed_turns"],1)


    def test_long_archive_indexes_once_and_preserves_old_exact_sources(self):
        for end in (1,256,513):
            b=bundle(end)
            # Simulate the bounded active scene, not a second world engine.
            b["pair"]["packet"]["native_scene"]["history"]=b["pair"]["packet"]["native_scene"]["history"][(end-1)//256*256:]
            raw=encode(b);h=hash_text(raw)
            stored=pack(self.c,raw,h)
            self.assertEqual(unpack(self.c,stored,h),b)
            self.assertEqual(self.c.execute("SELECT COUNT(*) FROM native_archive_turns").fetchone()[0],end)
        self.assertEqual(source(self.c,2)["entry"],turn(1)["packet"]["consequences"][0])
        self.assertEqual(source(self.c,1026)["entry"],turn(513)["packet"]["consequences"][0])
        self.assertEqual(audit_index(self.c)["indexed_events"],1026)


    def test_quality_receipt_reader_does_not_restore_513_historical_worlds(self):
        from unittest.mock import patch
        from local_web.archive_storage import index_quality,iter_quality
        self.c.execute("CREATE TABLE native_publications(revision INTEGER PRIMARY KEY,pair_digest TEXT,bundle_digest TEXT,private_json TEXT)")
        prior=[turn(i) for i in range(1,514)]
        expected=[]
        for i,t in enumerate(prior,1):
            brief_packet={"turn_hash":t["hash"],"witnesses":[],"motifs":[],"turning_points":[]}
            brief={"packet":brief_packet,"hash":digest(brief_packet)}
            receipt_packet={"status":"quality_approved","brief_hash":brief["hash"],"witness_performance":[]}
            receipt={"packet":receipt_packet,"hash":digest(receipt_packet)}
            q={"brief":brief,"receipt":receipt}
            pair_hash=digest({"fixture_pair":i});bundle_hash=digest({"fixture_bundle":i})
            self.c.execute("INSERT INTO native_publications VALUES(?,?,?,?)",(i,pair_hash,bundle_hash,"not loaded"))
            index_quality(self.c,{"pair":{"sha256":pair_hash,"packet":{"turns":[t]}},"quality":q},
                          i,pair_hash,bundle_hash)
            expected.append({"turn_hash":t["hash"],"quality":q})
        with patch("local_web.archive_storage.unpack",side_effect=AssertionError("World restored")):
            self.assertEqual(list(iter_quality(self.c,prior,expected_head=pair_hash)),expected)
            with self.assertRaises(ValueError):list(iter_quality(self.c,prior,expected_head="changed"))
            self.c.execute("UPDATE native_archive_quality SET turn_hash='wrong' WHERE revision=42")
            with self.assertRaises(ValueError):list(iter_quality(self.c,prior,expected_head=pair_hash))
