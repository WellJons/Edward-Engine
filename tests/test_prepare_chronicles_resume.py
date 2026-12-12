import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from zipfile import ZipFile
from scripts.prepare_chronicles_resume import prepare_resume

class ResumeKitTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.kit=self.root/"kit.zip"
        self.out=self.root/"out"
        self.boundary={"world":"fixture","revision":112,"minute":0,"source_scene":294,
            "source_id":"current","source_hash":"hash","endpoint":"Точная секунда"}
        config={k:k for k in ("runbook","protocol","v5","narrative_package","current_point")}
        config["canon_world"]="chronicles"
        with ZipFile(self.kit,"w") as z:
            for n,p in (("boundary.json",self.boundary),
                ("live_history_documents.json",{"boundary":self.boundary,"documents":[]}),
                ("encounter_draft.json",{"boundary":self.boundary,"actors":[]}),
                ("notion_config.json",config)):
                z.writestr(n,json.dumps(p))
        self.page={"id":"current","properties":{"Порядок":294,"Статус":"Текущая",
            "Конечная секунда":"Точная секунда"}}
        self.memory={"packet":{"story":{"packet":{"current_scene":self.page}}}}
    def test_prepares_existing_source_without_activating(self):
        with patch("scripts.prepare_chronicles_resume.canon_memory.prepare",return_value=self.memory), \
            patch("scripts.prepare_chronicles_resume.canon_memory._save") as save, \
            patch("scripts.prepare_chronicles_resume.capture_current",return_value=({"capture":"fixture"},{"boundary":self.boundary},{"actor_count":46})) as capture, \
            patch("scripts.prepare_chronicles_resume.projections",return_value={"stages":{"identities":{"status":"prepared"}}}) as projections:
            result=prepare_resume(self.kit,self.out,reader=Mock(),reviewer="fixture")
            self.assertFalse(result["canonical_activation_allowed"])
            self.assertEqual(result["source_scene"],294)
            self.assertTrue((self.out/"capture.json").is_file())
            self.assertTrue((self.out/"report.json").is_file())
            capture.assert_called_once_with(self.boundary,canon_world="chronicles")
            save.assert_called_once_with(self.out.resolve()/"notion-memory",self.memory)
            projections.assert_called_once()
    def test_changed_endpoint_stops_before_capture(self):
        self.page["properties"]["Конечная секунда"]="Другая сцена"
        with patch("scripts.prepare_chronicles_resume.canon_memory.prepare",return_value=self.memory), \
            patch("scripts.prepare_chronicles_resume.capture_current") as capture:
            with self.assertRaises(ValueError):
                prepare_resume(self.kit,self.out,reader=Mock(),reviewer="fixture")
            capture.assert_not_called()
            self.assertFalse(self.out.exists())
