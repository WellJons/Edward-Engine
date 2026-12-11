"""Pure boundary tests; integration needs Concordia's pinned native environment."""
import copy
import json
import threading
import unittest
from core.turns import digest
from integrations.adventure_regional_events import KIND, PREFIX, _state_key, scan_session


class FakeWorld:
    def __init__(self):
        self.lock = threading.RLock()
        self.clock_minutes = 75
        self.entries = []
        self.facts = {}

    def get_narrative_log(self):
        return copy.deepcopy(self.entries)

    def to_dict(self):
        return {"world_facts": copy.deepcopy(self.facts)}

    def retain(self, candidate):
        receipt = candidate | {"minute": self.clock_minutes,
                               "reviewer": "Tested native consequence and independent interpretation"}
        self.facts[_state_key(candidate["polity"], candidate["event_id"])] = (
            candidate["status"] + ":" + candidate["fingerprint"])
        self.entries.append({"kind": KIND, "actor": "StoryDirector",
                             "text": json.dumps(receipt, sort_keys=True)})


class FakeMacro:
    def __init__(self, world):
        self.world = world
        self.cycle = 1
        self._context = type("Context", (), {"planet": type("Planet", (), {
            "civ": type("Civ", (), {"polities": {"east": object(), "west": object()}})()
        })()})()
        self.crises = {"east": [], "west": []}

    def due_cycle(self):
        return 1

    def polity_crisis_review(self, polity, *, scope):
        packet = {"scope": scope, "polity": polity,
                  "minute": self.world.clock_minutes, "crises": copy.deepcopy(self.crises[polity])}
        return {"packet": packet, "hash": digest(packet)}


def crisis(detail="Grain failed", kind="famine"):
    return {"kind": kind, "title": "Harvest shortfall", "detail": detail,
            "turns": 2, "where": "western village"}


class RegionalEventsTests(unittest.TestCase):
    def setUp(self):
        self.world = FakeWorld()
        self.macro = FakeMacro(self.world)
        self.session = (type("Sim", (), {"ledger": self.world})(), None, None, None, self.macro)

    def scan(self):
        return scan_session(self.session, scope="synthetic")

    def test_native_crisis_is_private_and_not_reannounced_every_cycle(self):
        self.macro.crises["west"] = [crisis()]
        one = self.scan()
        self.assertEqual(1, len(one))
        self.assertEqual("active", one[0]["status"])
        self.assertEqual([], self.world.entries)
        self.world.retain(one[0])
        self.assertEqual([], self.scan())
        self.world.entries.clear()  # native 2000-entry log may prune old receipts
        self.assertEqual([], self.scan())
        self.macro.crises["west"][0]["turns"] = 1
        self.assertEqual([], self.scan())
        self.macro.crises["west"][0]["detail"] = "Food riots began"
        changed = self.scan()
        self.assertEqual(one[0]["event_id"], changed[0]["event_id"])
        self.assertNotEqual(one[0]["fingerprint"], changed[0]["fingerprint"])
        self.world.retain(changed[0])
        self.macro.crises["west"] = []
        ended = self.scan()
        self.assertEqual("resolved", ended[0]["status"])
        self.assertEqual(changed[0]["event_id"], ended[0]["event_id"])
        self.world.retain(ended[0])
        self.assertEqual([], self.scan())
        self.macro.crises["west"] = [crisis("Food riots began")]
        self.assertEqual("active", self.scan()[0]["status"])

    def test_cross_region_isolation_and_tamper_detection(self):
        self.macro.crises["east"] = [crisis("Pest outbreak")]
        self.macro.crises["west"] = [crisis("Drought")]
        events = self.scan()
        self.assertEqual({"east", "west"}, {e["polity"] for e in events})
        self.assertEqual(2, len({e["event_id"] for e in events}))
        self.world.retain(events[0])
        self.assertEqual(1, len(self.scan()))
        self.world.facts[_state_key(events[0]["polity"], events[0]["event_id"])] = "forged"
        with self.assertRaises(ValueError):
            self.scan()

    def test_unsupported_crisis_and_duplicate_protection(self):
        self.macro.crises["east"] = [crisis(kind="dragon")]
        with self.assertRaises(ValueError):
            self.scan()
        self.macro.crises["east"] = [crisis(), crisis("Different details")]
        with self.assertRaises(ValueError):
            self.scan()
        with self.assertRaises(ValueError):
            scan_session(self.session, scope="canon")


if __name__ == "__main__":
    unittest.main()
