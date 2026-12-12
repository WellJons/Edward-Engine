"""Private, source-bound Notion character profile mapping tests."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from core.archive import ArchiveError
from core.turns import digest
from integrations.notion_canon_reader import NotionCanonReader
from integrations.canon_migration_mapping import prepare_mapping
from integrations.canon_migration_notion_profiles import (
    character_index,validate_character_index,prepare_notion_profiles,
    validate_notion_profiles,validate_notion_profile_receipt,profile_summary)
from local_web import canon_memory
from test_notion_canon_reader import (
    FakeNotion,page,rich,relation,add_empty_blocks,page_mention)
from test_canon_migration_mapping import fixture as legacy_fixture,pack as pack_legacy

def uid(n):return "00000000-0000-4000-8000-"+str(n).zfill(12)

METHODS=[uid(i) for i in range(101,105)]
POINT,SCENE,CARD,THREAD,PRED,WORLD,ARC=[uid(i) for i in range(105,112)]

def rich_prop(value):
    return {"type":"rich_text","rich_text":rich(value)}

class NotionProfileMigrationTests(unittest.TestCase):
    def setUp(self):
        self.http=FakeNotion()
        for ident in [*METHODS,POINT,SCENE,CARD,THREAD,PRED,WORLD,ARC]:
            self.http.pages[ident]=page(ident,"Fixture")
            add_empty_blocks(self.http,ident)
        self.http.pages[POINT]=page(POINT,"Current point")
        self.http.blocks[(POINT,None)]={"results":[page_mention(uid(120),SCENE)],"has_more":False}
        self.http.pages[SCENE]=page(SCENE,"Current scene",{
            "Статус":{"type":"status","status":{"name":"Текущая"}},
            "Порядок":{"type":"number","number":294},
            "Персонажи":relation("","people",[CARD]),
            "Нарративные нити":relation("","threads",[THREAD]),
            "Причинные предшественники":relation("","preds",[PRED]),
            "Объекты мира":relation("","world",[WORLD]),
            "Арка":relation("","arc",[ARC])})
        self.http.pages[CARD]=page(CARD,"Вельдора",{
            "Роль":rich_prop("Командир передового отряда."),
            "Личная цель / желание":rich_prop("Вернуть людей домой."),
            "Характер / речь":rich_prop("Говорит коротко, не повышает голос без причины."),
            "Знания / границы":rich_prop("Знает только то, что получила через собственных свидетелей."),
            "Эмоциональная память":rich_prop("Помнит цену прежнего отступления."),
            "Моральная граница":rich_prop("Не оставляет раненых."),
            "Связи внутри группы":rich_prop("Доверяет тем, кто выдержал её приказ."),
            "Связь с Эдом":rich_prop("Пока оценивает его по поступкам."),
            "Текущая локация":rich_prop("Кхайр-Таан"),
            "Статус":{"type":"status","status":{"name":"Жива"}},
            "Состояние":rich_prop("Восстанавливается после боя.")})
        for ident in [*METHODS,POINT,SCENE,CARD,THREAD,PRED,WORLD,ARC]:
            if (ident,None) not in self.http.blocks:add_empty_blocks(self.http,ident)
        self.memory=canon_memory.prepare(NotionCanonReader(self.http),
            runbook=METHODS[0],protocol=METHODS[1],v5=METHODS[2],
            narrative_package=METHODS[3],current_point=POINT,current_scene=SCENE,predecessors=1)
        data=legacy_fixture()
        self.capture=pack_legacy(data)
        self.capture["packet"]["boundary"]["source_id"]=SCENE
        self.capture["packet"]["boundary"]["source_scene"]=294
        self.capture["hash"]=digest(self.capture["packet"])
        self.identities=prepare_mapping(self.capture,
            identities={"human":"Traveler","n1":"Sailor","n2":"Clerk"},reviewer="fixture")
        self.manifest=[{"actor":"n1","page_id":CARD,
            "evidence":"Reviewer reconciled the exact character card to the runtime actor."}]

    def test_explicit_mapping_uses_exact_notion_card_without_name_guessing(self):
        index=character_index(self.memory)
        summary=validate_character_index(self.memory,index)
        self.assertEqual(len(summary["cards"]),1)
        self.assertEqual(summary["cards"][0]["title"],"Вельдора")
        profiles=prepare_notion_profiles(self.capture,self.identities,self.memory,
            mappings=self.manifest,reviewer="fixture")
        p=validate_notion_profiles(self.capture,self.identities,self.memory,profiles)
        record=p["profiles"][0]
        self.assertEqual(record["actor"],"n1")
        self.assertEqual(record["native_name"],"Sailor")
        self.assertEqual(record["notion_title"],"Вельдора")
        self.assertEqual(record["profile_fields"]["Роль"],"Командир передового отряда.")
        self.assertNotIn("Текущая локация",record["profile_fields"])
        self.assertEqual(record["excluded_dynamic_state_fields"],["Текущая локация","Статус","Состояние"])
        self.assertIn("Текущая локация",record["source_page"]["properties"])
        self.assertTrue(record["eligible_for_personality_projection"])
        self.assertTrue(record["knowledge_boundary_ready"])
        self.assertEqual(record["source_origin"]["kind"],"current_scene_participant")
        self.assertIsNone(record["source_origin_page"])
        self.assertEqual(p["current_scene_page"]["id"],SCENE)
        self.assertEqual(validate_notion_profile_receipt(self.capture,self.identities,profiles)["current_scene_id"],SCENE)
        self.assertEqual(p["coverage"]["unmapped_actor_ids"],["human","n2"])
        self.assertFalse(p["model_export_allowed"])
        self.assertFalse(p["knowledge_inference_allowed"])
        self.assertFalse(p["canonical_activation_allowed"])
        self.assertEqual(profile_summary(profiles)["mapped_actor_count"],1)

    def test_missing_personality_fields_are_reported_not_filled_from_legacy(self):
        self.http.pages[CARD]["properties"].pop("Характер / речь")
        self.http.pages[CARD]["properties"].pop("Личная цель / желание")
        memory=canon_memory.prepare(NotionCanonReader(self.http),
            runbook=METHODS[0],protocol=METHODS[1],v5=METHODS[2],
            narrative_package=METHODS[3],current_point=POINT,current_scene=SCENE,predecessors=1)
        profiles=prepare_notion_profiles(self.capture,self.identities,memory,
            mappings=self.manifest,reviewer="fixture")
        record=profiles["packet"]["profiles"][0]
        self.assertFalse(record["eligible_for_personality_projection"])
        self.assertEqual(record["missing_personality_fields"],["Личная цель / желание","Характер / речь"])
        self.assertNotIn("Характер / речь",record["profile_fields"])
        self.assertNotIn("traits",record)
        self.assertEqual(profiles["packet"]["coverage"]["personality_blocked_actor_ids"],["n1"])

    def test_stale_boundary_duplicate_mapping_and_tampering_fail_closed(self):
        stale=copy.deepcopy(self.capture)
        stale["packet"]["boundary"]["source_scene"]=293
        stale["hash"]=digest(stale["packet"])
        stale_identity=prepare_mapping(stale,identities=self.identities["packet"]["identities"],reviewer="fixture")
        with self.assertRaises(ArchiveError):
            prepare_notion_profiles(stale,stale_identity,self.memory,mappings=self.manifest,reviewer="fixture")
        with self.assertRaises(ArchiveError):
            prepare_notion_profiles(self.capture,self.identities,self.memory,
                mappings=self.manifest*2,reviewer="fixture")
        profiles=prepare_notion_profiles(self.capture,self.identities,self.memory,
            mappings=self.manifest,reviewer="fixture")
        changed=copy.deepcopy(profiles)
        changed["packet"]["profiles"][0]["source_page"]["title"]="Изменено"
        changed["hash"]=digest(changed["packet"])
        with self.assertRaises(ArchiveError):
            validate_notion_profiles(self.capture,self.identities,self.memory,changed)

    def test_cli_index_and_prepare_do_not_open_chat_store(self):
        from scripts.prepare_notion_profiles import main
        from contextlib import redirect_stdout
        import io
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            index_out=root/"index.json"
            with patch("sys.argv",["prepare_notion_profiles","--data",folder,"index","--out",str(index_out)]),\
                patch("local_web.canon_memory.load",return_value=self.memory),redirect_stdout(io.StringIO()) as out:
                main()
            self.assertEqual(json.loads(out.getvalue())["card_count"],1)
            capture=root/"capture.json";identities=root/"identities.json";manifest=root/"manifest.json"
            output=root/"profiles.json"
            capture.write_text(json.dumps(self.capture),encoding="utf-8")
            identities.write_text(json.dumps(self.identities),encoding="utf-8")
            manifest.write_text(json.dumps({"mappings":self.manifest}),encoding="utf-8")
            with patch("sys.argv",["prepare_notion_profiles","--data",folder,"prepare",
                "--capture",str(capture),"--identities",str(identities),
                "--manifest",str(manifest),"--reviewer","fixture","--out",str(output)]),\
                patch("local_web.canon_memory.load",return_value=self.memory),redirect_stdout(io.StringIO()) as out:
                main()
            self.assertEqual(json.loads(out.getvalue())["mapped_actor_count"],1)
            self.assertTrue(output.exists())
            self.assertFalse((root/"chat.sqlite3").exists())


    def test_writable_or_unversioned_character_source_is_rejected(self):
        changed=copy.deepcopy(self.memory)
        page=changed["packet"]["story"]["packet"]["participants"][0]
        page["write_allowed"]=True
        page["source_hash"]=digest({k:v for k,v in page.items() if k!="source_hash"})
        changed["packet"]["story"]["hash"]=digest(changed["packet"]["story"]["packet"])
        changed["hash"]=digest(changed["packet"])
        with self.assertRaises(ArchiveError):
            character_index(changed)


    def test_existing_database_card_identity_resolves_without_name_matching(self):
        from integrations.canon_migration_notion_profiles import prepare_bound_profiles
        data=legacy_fixture()
        for row in data["canon_character_state"]+data["canon_agent_grounding"]:
            if row["actor"]=="n1":row["source_id"]=CARD
        for row in data["canon_source_snapshots"]:
            if row["source_id"]=="n1-card":row["source_id"]=CARD
        capture=pack_legacy(data)
        capture["packet"]["boundary"].update(source_id=SCENE,source_scene=294)
        capture["hash"]=digest(capture["packet"])
        identities=prepare_mapping(capture,identities=self.identities["packet"]["identities"],reviewer="fixture")
        profiles=prepare_bound_profiles(capture,identities,self.memory,reviewer="fixture")
        self.assertEqual(profiles["packet"]["mappings"][0]["actor"],"n1")
        self.assertEqual(profiles["packet"]["mappings"][0]["page_id"],CARD)
        self.assertEqual(profiles["packet"]["coverage"]["unmapped_actor_ids"],["human","n2"])
        self.assertEqual(validate_notion_profiles(capture,identities,self.memory,profiles)["current_scene_id"],SCENE)
        with self.assertRaises(ArchiveError):
            prepare_bound_profiles(self.capture,self.identities,self.memory,reviewer="fixture")


if __name__=="__main__":unittest.main()
