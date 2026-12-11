"""Pinned Adventure FrontierArchitect generates a real resident, not a mock NPC."""
import copy
import json
import os
import unittest


@unittest.skipUnless(os.environ.get("EDWARD_REQUIRE_NATIVE_FRONTIER") == "1",
                     "Requires pinned Concordia native adventure")
class FrontierResidentTests(unittest.TestCase):
    def test_native_existing_stub_expansion_adds_one_unique_person_on_fork(self):
        from examples.adventure import runner
        from scripts.native_session_rehearsal import initial, factory, snapshot, close
        from integrations.adventure_frontier_casting import discover, stage
        from integrations.adventure_checkpoint import restore
        class FrontierModel(runner.RichLocalMockModel):
            def sample_text(self, prompt, **kwargs):
                if "You are the Frontier Architect" in prompt:
                    return json.dumps({
                        "name": "Ferry Artisans Quarter",
                        "description": "A cramped road of soot-dark workshops and wet brick.",
                        "affordances": ["rusted parcel box", "broken wheel", "ledger"],
                        "exits": {"west": "Flood Court"},
                        "npc": {
                            "name": "Sela Vorn",
                            "role_summary": "Scarred wheelwright in an old patched apron.",
                            "goal": "Recover the stolen gears without abandoning her apprentice.",
                            "traits": "Terse when nervous; insists on exact measurements.",
                            "formative_memories": [
                                "The flood swept away her family's forge.",
                                "Her apprentice once saved a traveler from the water.",
                            ],
                            "faction": "", "secret": "She lost the gear receipt.",
                            "wound": "She fears betraying her apprentice."}})
                return super().sample_text(prompt, **kwargs)

        session=initial([])
        restored=None
        try:
            w=session[0].ledger
            w.expand_location(w.player_location_id,
                description="The old ferry crossing remains unchanged.",
                exits={"east":"Ferry Artisans Quarter"})
            base=snapshot(session)
            retained=copy.deepcopy(base)
            make=lambda:factory([],model=FrontierModel())
            offer=discover(base,scope="synthetic",factory=make)
            self.assertIn("ferry_artisans_quarter",
                          [x["location_id"] for x in offer["packet"]["targets"]])
            with self.assertRaises(ValueError):
                stage(base,offer,location_id="unknown_location",
                    reviewer="A grounded independent native frontier reviewer",
                    scope="synthetic",factory=make)
            result=stage(base,offer,location_id="ferry_artisans_quarter",
                reviewer="A grounded independent native frontier reviewer",
                scope="synthetic",factory=make)["packet"]
            self.assertFalse(result["publication_allowed"])
            self.assertEqual(["Sela Vorn"],result["receipt"]["resident_names"])
            self.assertEqual(retained,base)
            self.assertIsNone(w.get_npc("Sela Vorn"))
            restored=restore(result["world"],factory=make,scope="synthetic")
            npc=restored[0].ledger.get_npc("Sela Vorn")
            self.assertIsNotNone(npc)
            self.assertTrue(npc.sub_minds)
            self.assertEqual("Recover the stolen gears without abandoning her apprentice.",npc.goal)
            self.assertEqual("ferry_artisans_quarter",npc.location_id)
            self.assertTrue(restored[0].ledger.get_location("ferry_artisans_quarter").expanded)
            following=discover(result["world"],scope="synthetic",factory=make)
            self.assertNotIn("ferry_artisans_quarter",
                             [x["location_id"] for x in following["packet"]["targets"]])
        finally:
            if restored is not None:
                close(restored)
            close(session)


if __name__=="__main__":
    unittest.main()
