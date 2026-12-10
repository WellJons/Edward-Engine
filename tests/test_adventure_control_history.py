"""Controller history contracts, no optional native engine needed."""
import copy
import unittest
from core.turns import digest
from integrations.adventure_control_history import validate_history

class ControllerHistoryTests(unittest.TestCase):
    def fixture(self):
        # Same world minute across two control changes: IDs, not time alone,
        # distinguish prior actions and responses from current authority.
        records=[
            {"id":"a","actor":"A","controller":"player","minute":10},
            {"id":"b","actor":"B","controller":"world","minute":10},
            {"id":"c","actor":"B","controller":"player","minute":10},
            {"id":"d","actor":"C","controller":"world","minute":10},
            {"id":"e","actor":"C","controller":"player","minute":10}]
        reactions=[{"id":"r","actor":"B","controller":"world","minute":10}]
        deaths=[{"actor":"A","minute":10},{"actor":"B","minute":10}]
        def epoch(previous,successor,death,rs,rr):
            return {"previous":previous,"successor":successor,"minute":10,
                "base":"a"*64,"handoff":"b"*64,"death":digest(death),
                "receipts":{"attempts":{r["id"]:digest(r) for r in rs},
                            "reactions":{r["id"]:digest(r) for r in rr}}}
        epochs=[epoch("A","B",deaths[0],records[:2],reactions),
                epoch("B","C",deaths[1],records[2:4],[])]
        return {"minute":10,"attempts":records,"reactions":reactions,
            "deaths":deaths,"controller_epochs":epochs}
    def test_exact_same_minute_epochs_and_current_authority(self):
        p=self.fixture()
        roles,minute=validate_history(p,"C",digest(p["controller_epochs"]))
        self.assertEqual(minute,10)
        self.assertEqual(roles,{("attempts","a"):"player",("attempts","b"):"world",
            ("attempts","c"):"player",("attempts","d"):"world",("reactions","r"):"world"})
        self.assertNotIn(("attempts","e"),roles)
    def test_tampering_and_missing_retained_receipt_fail_closed(self):
        p=self.fixture()
        anchor=digest(p["controller_epochs"])
        variants=[]
        for kind in ("attempts","reactions","deaths"):
            bad=copy.deepcopy(p)
            bad[kind].pop(0)
            variants.append(bad)
        bad=copy.deepcopy(p); bad["attempts"][1]["controller"]="player"; variants.append(bad)
        bad=copy.deepcopy(p); bad["attempts"][-1]["controller"]="world"; variants.append(bad)
        bad=copy.deepcopy(p); bad["attempts"][-1]["minute"]=9; variants.append(bad)
        bad=copy.deepcopy(p); bad["controller_epochs"].reverse(); variants.append(bad)
        bad=copy.deepcopy(p); bad["attempts"].append({"id":"late","actor":"A","controller":"world","minute":10}); variants.append(bad)
        bad=copy.deepcopy(p); bad["attempts"][-1]["target"]="B"; variants.append(bad)
        for bad in variants:
            with self.assertRaises(ValueError):
                validate_history(bad,"C",anchor)
        with self.assertRaises(ValueError):
            validate_history(p,"B",anchor)
        with self.assertRaises(ValueError):
            validate_history(p,"C",None)
        bad=copy.deepcopy(p)
        bad["controller_epochs"][1]["receipts"]["attempts"]["a"]=digest(p["attempts"][0])
        with self.assertRaises(ValueError):
            validate_history(bad,"C",digest(bad["controller_epochs"]))
    def test_legacy_checkpoints_without_history_remain_compatible(self):
        self.assertEqual(validate_history({},"Traveler",None),({},None))
        with self.assertRaises(ValueError):
            validate_history({},"Traveler","a"*64)
