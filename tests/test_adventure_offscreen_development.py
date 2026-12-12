"""World consequences, not distant narrative plans, may prompt private growth."""
import copy
import json
import unittest
from core.turns import digest
from integrations.adventure_offscreen_development import pending_sources


def event(id_,kind,text,actor="Oren"):
    return {"id":id_,"kind":kind,"actor":actor,"location_id":"watch_house",
            "clock":"Day 1 08:00","tick":1,"text":text}


def resolved(id_=3,beat="remote_promised_supply"):
    return event(id_,"offscreen_resolution",json.dumps({
        "beat":beat, "minute": 81,"changes":[
            {"fact":"edward.offscreen.promise","before":"open","after":"kept"}]}))


class RemotePersonalGrowthTests(unittest.TestCase):
    def setUp(self):
        self.log=[resolved()]
        self.facts={}
        self.actors={"Oren"}
        self.fired={"remote_promised_supply":1}

    def choose(self):
        return pending_sources(self.log,self.facts,self.actors,self.fired)

    def test_only_own_resolved_warm_storylet_can_change_private_character(self):
        rows=self.choose()
        self.assertEqual(1,len(rows))
        self.assertEqual("Oren",rows[0]["actor"])
        self.assertEqual(3,rows[0]["source_id"])
        self.assertEqual(digest(self.log[0]),rows[0]["source_hash"])
        self.assertEqual([],pending_sources(self.log,self.facts,{"Tarin"},self.fired))
        self.assertEqual(self.log,[resolved()])

    def test_reviewed_change_and_no_change_do_not_repeat(self):
        row=self.choose()[0]
        self.log.append(event(4,"psychology_review",json.dumps({
            "actor":"Oren","source_id":row["source_id"]})))
        self.assertEqual([],self.choose())
        self.log.pop()
        self.facts["edward.psychology.disposition."+digest({
            "actor":"Oren","source":row["source_id"]})]="fixture-hash"
        self.assertEqual([],self.choose())

    def test_reject_intention_unfired_storylet_and_unresolved_effect(self):
        self.assertEqual([],pending_sources(
            [event(3,"offscreen_intention",self.log[0]["text"])],
            {},{"Oren"},self.fired))
        self.assertEqual([],pending_sources(
            [event(3,"offscreen_resolution",self.log[0]["text"],actor="Mera")],
            {},{"Oren"},self.fired))
        with self.assertRaises(ValueError):
            pending_sources([event(3,"offscreen_resolution",json.dumps({
                "beat":"remote_promised_supply","minute":81,"changes":[]}))],
                {},self.actors,self.fired)
        with self.assertRaises(ValueError):
            pending_sources(self.log,{},self.actors,{"remote_promised_supply":0})
        with self.assertRaises(ValueError):
            pending_sources(self.log,{},self.actors,self.fired,limit=0)

    def test_newest_first_bounded_and_stable(self):
        log=[resolved(3),resolved(9),resolved(12)]
        self.assertEqual([12,9], [x["source_id"] for x in
            pending_sources(log,{},self.actors,self.fired,limit=2)])


    def test_addressed_dialogue_is_independent_personal_source_for_both_participants(self):
        from integrations.adventure_offscreen_development import dialogue_participants
        line=event(8,"offscreen_address",json.dumps({"address":{"recipient":"Mera",
            "words":"I refuse to finance this order."}}))
        self.assertEqual(dialogue_participants(line),("Oren","Mera"))
        actors={"Oren","Mera","Tarin"}
        rows=pending_sources([line],{},actors,{})
        self.assertEqual([x["actor"] for x in rows],["Oren","Mera"])
        self.assertTrue(all(x["source_hash"]==digest(line) for x in rows))
        facts={"edward.psychology.disposition."+digest({"actor":"Oren","source":8}):"review"}
        self.assertEqual(["Mera"],[x["actor"] for x in pending_sources([line],facts,actors,{})])
        newer=event(9,"offscreen_address",json.dumps({"address":{"recipient":"Oren",
            "words":"Then explain your proposal."}}),actor="Mera")
        rows=pending_sources([line,newer],{},actors,{})
        self.assertEqual([9,9],[x["source_id"] for x in rows])
        self.assertEqual(["Mera","Oren"],[x["actor"] for x in rows])
        self.assertEqual([],pending_sources([line,newer],{},{"Tarin"},{}))
        self.assertEqual((),dialogue_participants(line|{"kind":"offscreen_intention"}))
        self.assertEqual((),dialogue_participants(line|{"text":"not a receipt"}))


if __name__=="__main__":
    unittest.main()
