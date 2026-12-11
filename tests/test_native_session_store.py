"""Crash, duplicate request and private storage tests (no native dependencies)."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from core import native_session_store as s
from core.turns import digest


class NativePrivateStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/"one_session"

    def test_only_host_model_metadata_is_excluded_from_original_restoration(self):
        from integrations.adventure_checkpoint import _digest
        from scripts.native_continuous import _same_native_checkpoint
        import copy
        macro_native={"entities":{},"game_masters":{},"checkpoint_counter":4}
        authoritative={"schema":1,"scope":"synthetic","minute":11,
                       "resource_stock":{"grain":7},
                       "native_world":{"npcs":["Oren"]},
                       "native_adventure":{"checkpoint_counter":1,
                           "entities":{"Oren":{"components":{"memory":["known"]},
                                               "component_info":{"cache":"old"}}},
                           "game_masters":{"GM":{"components":{"ledger":{"tick":11}},
                                                 "component_info":{"cache":"old"}}}},
                       "notices":{"bus":{"history":[{"time":11,"topic":"fixture"}]}},
                       "macro":{"schema":1,
                           "native_checkpoint_json":json.dumps(macro_native)}}
        original={"packet":copy.deepcopy(authoritative),
                  "sha256":_digest(authoritative)}
        sealed=copy.deepcopy(original)
        sealed["packet"].update(diagnostic_model_mode="fixture",
                                diagnostic_model_profile={"mode":"fixture"})
        sealed["sha256"]=_digest(sealed["packet"])
        self.assertTrue(_same_native_checkpoint(original,sealed))
        native_ui_roundtrip=copy.deepcopy(original)
        native_ui_roundtrip["packet"]["native_adventure"]["checkpoint_counter"]=12
        native_ui_roundtrip["packet"]["native_adventure"]["entities"]["Oren"]["component_info"]["cache"]="updated"
        native_ui_roundtrip["sha256"]=_digest(native_ui_roundtrip["packet"])
        self.assertTrue(_same_native_checkpoint(native_ui_roundtrip,sealed))
        native_memory_corrupt=copy.deepcopy(original)
        native_memory_corrupt["packet"]["native_adventure"]["entities"]["Oren"]["components"]["memory"]=["unknown"]
        native_memory_corrupt["sha256"]=_digest(native_memory_corrupt["packet"])
        self.assertFalse(_same_native_checkpoint(native_memory_corrupt,sealed))
        native_topicbus_roundtrip=copy.deepcopy(original)
        native_topicbus_roundtrip["packet"]["notices"]["bus"]["history"][0]["time"]=11.0
        native_topicbus_roundtrip["sha256"]=_digest(native_topicbus_roundtrip["packet"])
        self.assertNotEqual(native_topicbus_roundtrip["sha256"],original["sha256"])
        self.assertTrue(_same_native_checkpoint(native_topicbus_roundtrip,sealed))
        different_counter=copy.deepcopy(original)
        different_counter["packet"]["macro"]["native_checkpoint_json"]=json.dumps(
            macro_native|{"checkpoint_counter":9},sort_keys=True)
        different_counter["sha256"]=_digest(different_counter["packet"])
        self.assertTrue(_same_native_checkpoint(different_counter,sealed))
        changed_macro=copy.deepcopy(original)
        changed_macro["packet"]["macro"]["native_checkpoint_json"]=json.dumps(
            macro_native|{"actual_world_change":True})
        changed_macro["sha256"]=_digest(changed_macro["packet"])
        self.assertFalse(_same_native_checkpoint(changed_macro,sealed))
        changed=copy.deepcopy(original)
        changed["packet"]["resource_stock"]["grain"]=8
        changed["sha256"]=_digest(changed["packet"])
        self.assertFalse(_same_native_checkpoint(changed,sealed))
        changed=copy.deepcopy(original)
        changed["packet"]["native_world"]["npcs"].append("Forged NPC")
        changed["sha256"]=_digest(changed["packet"])
        self.assertFalse(_same_native_checkpoint(changed,sealed))

    def test_native_memory_source_text_is_immutable_but_duplicate_index_is_rebuilt(self):
        import copy
        from scripts.native_continuous import _native_restorable_data
        bank={"stored_hashes":[hash(("secret memory",))],
              "memory_bank":json.dumps({
                  "text":{"0":"secret memory"},"embedding":{"0":[0.4,0.6]}})}
        native={"entities":{"Oren":{
            "components":{"context_components":{"__memory__":{"memory_bank":bank}}}}},
            "game_masters":{"GM":{"components":{"context_components":{
                "__roster_manager__":{"live_entity_states":{
                    "Mera":{"context_components":{"__memory__":{
                        "memory_bank":copy.deepcopy(bank)}}}}}}}}}}
        original=copy.deepcopy(native)
        old_process=copy.deepcopy(native)
        old_process["entities"]["Oren"]["components"]["context_components"]["__memory__"]["memory_bank"]["stored_hashes"]=[123456]
        old_process["game_masters"]["GM"]["components"]["context_components"]["__roster_manager__"]["live_entity_states"]["Mera"]["context_components"]["__memory__"]["memory_bank"]["stored_hashes"]=[654321]
        self.assertEqual(_native_restorable_data(old_process),
                         _native_restorable_data(native,check_rebuilt_hashes=True))
        self.assertEqual(native,original)
        changed=copy.deepcopy(native)
        changed_bank=changed["entities"]["Oren"]["components"]["context_components"]["__memory__"]["memory_bank"]
        changed_bank["memory_bank"]=json.dumps({
            "text":{"0":"forged memory"},"embedding":{"0":[0.4,0.6]}})
        self.assertNotEqual(_native_restorable_data(original),
                            _native_restorable_data(changed))
        with self.assertRaises(ValueError):
            _native_restorable_data(changed,check_rebuilt_hashes=True)

    def test_locked_writer_and_pending_recovery(self):
        with s.locked(self.root) as root:
            self.assertIsNone(s.current(root))
            with self.assertRaises(RuntimeError):
                with s.locked(root):
                    pass
            s.write_pending(root,"first","candidate",{"request":"first","value":"safe"})
            self.assertEqual({"request":"first","value":"safe"},
                             s.read_pending(root,"first"))
            with self.assertRaises(ValueError):
                s.write_pending(root,"first","candidate",{"request":"second"})
            self.assertIsNone(s.current(root))
        with s.locked(self.root) as root:
            self.assertEqual("safe",s.read_pending(root,"first")["value"])

    def test_fail_closed_corrupted_head_and_symlink(self):
        with s.locked(self.root) as root:
            s._atomic_json(root/"HEAD.json",{"schema":1,"commit":"invalid","sha256":"incorrect"})
            with self.assertRaises(ValueError):
                s.current(root)
        for request in ("../escape","a/b","a\\b","", "a "*50):
            with self.subTest(request=request),self.assertRaises(ValueError):
                s.request_id(request)
        s.request_id("good-request_22")
        with s.locked(self.root) as root:
            arbitrary=root/"pending"/"other.json"
            target=root/"pending"/"target.json"
            s._atomic_json(target,{"private":"original"},immutable=True)
            try:
                arbitrary.symlink_to(target)
            except (OSError,NotImplementedError):
                return
            with self.assertRaises(ValueError):
                s._atomic_json(arbitrary,{"private":"original"},immutable=True)

    def test_crash_after_immutable_pair_does_not_move_authoritative_head(self):
        def saved(revision,previous=None):
            pair={"packet":{"turns":[{"packet":{"revision":i,
                    "action":{"text":"Action "+str(i)}}}
                for i in range(1,revision+1)],
                "world":{"sha256":str(revision)*64}},
                "sha256":digest({"revision":revision})}
            action=pair["packet"]["turns"][-1]
            data={"base":previous,"world":pair["packet"]["world"]["sha256"],
                  "turn":action}
            return pair,{"packet":data,"sha256":digest(data)}
        first,approval1=saved(1)
        second,approval2=saved(2,first["sha256"])
        with patch("integrations.adventure_talemate_checkpoint.validate_session",
                   side_effect=lambda pair:pair["packet"]):
            with s.locked(self.root) as root:
                original=s.commit(root,req="original",action_hash=digest("Action 1"),
                    approval=approval1,pair=first,base_commit=None)
                real_replace=s.os.replace
                def break_before_pointer(src,dst):
                    if str(dst).endswith("HEAD.json"):
                        raise RuntimeError("Simulated OS power cut before atomic HEAD")
                    return real_replace(src,dst)
                with patch.object(s.os,"replace",side_effect=break_before_pointer):
                    with self.assertRaises(RuntimeError):
                        s.commit(root,req="next",action_hash=digest("Action 2"),
                            approval=approval2,pair=second,base_commit=original)
                self.assertEqual(original,s.current(root)["commit"])
                retried=s.commit(root,req="next",action_hash=digest("Action 2"),
                    approval=approval2,pair=second,base_commit=original)
                self.assertEqual(2,s.current(root)["record"]["revision"])
                self.assertNotEqual(original,retried)
                self.assertEqual(original,s.lookup(root,"original")["commit"])
                self.assertEqual(retried,s.lookup(root,"next")["commit"])

    def test_single_atomic_head_points_to_immutable_validated_pair(self):
        pair={"packet":{"turns":[{"packet":{"action":{"text":"Look"},
                 "revision":1}}]},
              "sha256":"a"*64}
        approval={"packet":{"base":None,"world":"b"*64,
                  "turn":pair["packet"]["turns"][0]},
                  "sha256":digest({"base":None,"world":"b"*64,
                                 "turn":pair["packet"]["turns"][0]})}
        pair["packet"]["world"]={"sha256":"b"*64}
        class Dummy:
            pass
        with patch("integrations.adventure_talemate_checkpoint.validate_session",
                   return_value=pair["packet"]):
            with s.locked(self.root) as root:
                sha=s.commit(root,req="first",action_hash=digest("Look"),
                             approval=approval,pair=pair,base_commit=None)
                head=s.current(root)
                self.assertEqual(sha,head["commit"])
                self.assertEqual(1,head["record"]["revision"])
                self.assertEqual(sha,s.commit(root,req="first",
                    action_hash=digest("Look"),approval=approval,
                    pair=pair,base_commit=None))
                self.assertEqual(sha,s.lookup(root,"first")["commit"])
                with self.assertRaises(ValueError):
                    s.commit(root,req="first",action_hash=digest("Different"),
                             approval=approval,pair=pair,base_commit=None)
                self.assertEqual(sha,s.current(root)["commit"])
                self.assertFalse(any((root/"pairs").glob("*.tmp")))
            # Simulated process restart; no live interpreter import necessary.
            self.assertEqual(sha,s.current(self.root)["commit"])


if __name__=="__main__":
    unittest.main()
