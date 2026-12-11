"""Claim boundary tests: a delivered report stays attributed and private."""
import copy
import json
import unittest

from integrations.adventure_regional_response import _validated_claim, _consumed_key


def report():
    claim = {"kind": "historical_polity_crisis_report", "macro_cycle": 3,
             "polity": "cedar", "crises": [
                 {"kind": "famine", "title": "Grain is scarce",
                  "detail": "Rations have fallen", "turns": None,
                  "where": {"people": "Cedar league"}}]}
    return {"from": "integration-test-session-s", "sent_minute": 30,
            "message_id": 1, "claim": json.dumps(claim),
            "evidence": "deep-time:fire_and_iron:polity-crises:" + "a" * 64}


class RegionalResponseContractTests(unittest.TestCase):
    def test_native_attributed_crisis_claim_is_not_global_truth(self):
        r = report()
        claim = _validated_claim(r)
        self.assertEqual("cedar", claim["polity"])
        self.assertEqual("famine", claim["crises"][0]["kind"])
        self.assertEqual("a"*64, r["evidence"].rsplit(":", 1)[-1])
        self.assertEqual(_consumed_key("integration-test-session-r", "Tarin", r),
                         _consumed_key("integration-test-session-r", "Tarin", r))
        self.assertNotEqual(_consumed_key("integration-test-session-r", "Tarin", r),
                            _consumed_key("integration-test-session-r", "Mera", r))
        newer = copy.deepcopy(r)
        newer["message_id"] = 2
        self.assertNotEqual(_consumed_key("integration-test-session-r", "Tarin", r),
                            _consumed_key("integration-test-session-r", "Tarin", newer))

    def test_actual_public_deep_time_treaty_report_can_be_delivered_privately(self):
        r=report()
        r["evidence"]="deep-time:fire_and_iron:civ.treaties:7:"+"b"*64
        r["claim"]=json.dumps({
            "kind":"historical_public_treaty_record","macro_cycle":2,
            "record":{"treaties":[{"kind":"coal",
                                   "parties":["Cedar league","Basalt clans"],
                                   "ticks_left":5}],
                      "embargoes":[],"breaches":{},
                      "caps":{"coal":4.0},
                      "kinds":{"coal":{"plural":"coal treaties","unit":"coal"}}}
        },sort_keys=True)
        claim=_validated_claim(r)
        self.assertEqual("historical_public_treaty_record",claim["kind"])
        self.assertEqual(2,claim["macro_cycle"])
        self.assertEqual(1,len(claim["record"]["treaties"]))
        with self.assertRaises(ValueError):
            _validated_claim(r|{"evidence":"fixture:fiction"})
        wrong=json.loads(r["claim"])
        wrong["record"]["pending"]=[{"proposer":"Cedar league"}]
        with self.assertRaises(ValueError):
            _validated_claim(r|{"claim":json.dumps(wrong)})
        wrong=json.loads(r["claim"])
        wrong["kind"]="current_world_truth"
        with self.assertRaises(ValueError):
            _validated_claim(r|{"claim":json.dumps(wrong)})
        wrong=json.loads(r["claim"])
        wrong["record"]["treaties"][0]["hidden_terms"]="secret treaty offer"
        with self.assertRaises(ValueError):
            _validated_claim(r|{"claim":json.dumps(wrong)})

    def test_rejects_fake_source_and_mutated_report_shape(self):
        original = report()
        attempts = []
        bad = copy.deepcopy(original); bad["evidence"] = "fixture:anything"; attempts.append(bad)
        bad = copy.deepcopy(original); bad["message_id"] = True; attempts.append(bad)
        bad = copy.deepcopy(original); bad["claim"] = "{broken"; attempts.append(bad)
        bad = copy.deepcopy(original); c = json.loads(bad["claim"]); c["crises"] = []; bad["claim"] = json.dumps(c); attempts.append(bad)
        bad = copy.deepcopy(original); c = json.loads(bad["claim"]); c["kind"] = "current_facts"; bad["claim"] = json.dumps(c); attempts.append(bad)
        bad = copy.deepcopy(original); c = json.loads(bad["claim"]); c["crises"][0]["kind"] = "victory"; bad["claim"] = json.dumps(c); attempts.append(bad)
        bad = copy.deepcopy(original); c = json.loads(bad["claim"]); c["crises"][0]["where"] = "unknown"; bad["claim"] = json.dumps(c); attempts.append(bad)
        for attempt in attempts:
            with self.subTest(attempt=attempt):
                with self.assertRaises(ValueError):
                    _validated_claim(attempt)


if __name__ == "__main__":
    unittest.main()
