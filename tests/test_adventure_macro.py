"""Original Deep Time full simulation and native checkpoint on local time."""
import importlib.util
import json
import os
import unittest

from integrations.adventure_macro import MacroBinding
from integrations.adventure_transport import Channel, NoticeBinding

native=importlib.util.find_spec("concordia") is not None
if os.getenv("EDWARD_REQUIRE_NATIVE_CONCORDIA")=="1" and not native:
    raise RuntimeError("Native Concordia required")
S="integration-test-market-scribe"
R="integration-test-town-merchant"
U="integration-test-unrelated"


class ScopeTests(unittest.TestCase):
    def test_canon_disabled(self):
        with self.assertRaises(ValueError):
            MacroBinding(None,minutes_per_cycle=60,scope="canonical")


@unittest.skipUnless(native,"Native Concordia dependency in dedicated CI")
class MacroTests(unittest.TestCase):
    def world(self):
        from examples.adventure.world_ledger import WorldLedger
        return WorldLedger(premise="Diagnostic only",player_name="Traveler",
                           starting_location_name="Station")

    def test_native_macro_elapsed_cycles_restore_and_delayed_market(self):
        world=self.world()
        macro=MacroBinding(world,minutes_per_cycle=60,scope="synthetic")
        notice=NoticeBinding(world,[Channel(S,R,30)],scope="synthetic")
        restored=None
        other_notice=None
        try:
            start=macro.director_state()
            world.advance_clock(59)
            self.assertEqual(macro.sync(),0)
            self.assertEqual(macro.cycle,0)
            world.advance_clock(1)
            self.assertEqual(macro.sync(),1)
            self.assertEqual(macro.sync(),0)
            self.assertEqual(macro.cycle,1)
            self.assertNotEqual(macro.director_state()["history"],start["history"])
            self.assertEqual(len(macro.director_state()["civilization"]["polities"]),3)
            macro.public_market_report(notice,sender=S,recipient=R)
            self.assertEqual(notice.received(R),"")
            world.advance_clock(15)
            self.assertEqual(macro.sync(),0)
            packet=json.loads(json.dumps({"world":world.to_dict(),
                "macro":macro.snapshot(),"notice":notice.snapshot()},allow_nan=False))
            fresh=self.world()
            fresh.load_dict(packet["world"])
            restored=MacroBinding.restore(fresh,packet["macro"],scope="synthetic")
            other_notice=NoticeBinding.restore(fresh,packet["notice"],scope="synthetic")
            self.assertEqual(restored.cycle,1)
            self.assertEqual(restored.director_state()["civilization"],
                             macro.director_state()["civilization"])
            fresh.advance_clock(14)
            self.assertEqual(other_notice.received(R),"")
            fresh.advance_clock(1)
            self.assertIn("prices",other_notice.received(R))
            self.assertIn("deep-time:fire_and_iron:econ.prices:",other_notice.received(R))
            self.assertEqual(other_notice.received(U),"")
            self.assertEqual(notice.received(R),"")
            # Two native macro cycles across a single large local time jump.
            fresh.advance_clock(90)
            self.assertEqual(restored.sync(),2)
            self.assertEqual(restored.cycle,3)
            self.assertEqual(macro.cycle,1)
            world.advance_clock(105)
            self.assertEqual(macro.sync(),2)
            self.assertEqual(macro.cycle,3)
            for key in ("civilization","market","history","moves"):
                self.assertEqual(json.dumps(restored.director_state()[key],sort_keys=True),
                                 json.dumps(macro.director_state()[key],sort_keys=True),key)
            self.assertEqual(other_notice.received(R),notice.received(R))
        finally:
            if other_notice: other_notice.close()
            if restored: restored.close()
            notice.close()
            macro.close()

    def test_catchup_budget_and_stale_checkpoint(self):
        world=self.world()
        macro=MacroBinding(world,minutes_per_cycle=60,max_cycles=2,scope="synthetic")
        try:
            world.advance_clock(60)
            with self.assertRaises(ValueError):
                macro.snapshot()
            self.assertEqual(macro.sync(),1)
            world.advance_clock(120)
            with self.assertRaises(ValueError):
                macro.sync()
            self.assertEqual(macro.cycle,1)
        finally:
            macro.close()


    def test_native_treaty_policy_change_is_private_and_not_repeated(self):
        from types import SimpleNamespace
        from examples.deep_time.world import publishing
        from integrations.adventure_macro_treaties import (
            scan_session, STATE_KEY, RECEIPT_KIND)
        from core.turns import digest
        w=self.world()
        macro=MacroBinding(w,minutes_per_cycle=60,scope="synthetic",treaties_enabled=True)
        try:
            planet=macro._context.planet
            names={key:p.name for key,p in planet.civ.polities.items()}
            a,b,c=sorted(names)
            session=(SimpleNamespace(ledger=w),None,None,None,macro)
            publishing.publish_state(macro._context.bus,planet,"Diagnostic generation 0")
            first=scan_session(session,scope="synthetic")
            if first is not None:
                # The native public treaty universe can have an initial
                # baseline; it must not be interpreted as a treaty created.
                self.assertEqual(0,first["packet"]["counts"]["treaties"])
            self.assertIsNotNone(planet.treaties.propose(a,b,names,tick=0))
            self.assertIsNotNone(planet.treaties.answer(b,True,tick=0))
            publishing.publish_state(macro._context.bus,planet,"Diagnostic generation 0")
            one=scan_session(session,scope="synthetic")
            self.assertIsNotNone(one)
            self.assertGreaterEqual(one["packet"]["counts"]["treaties"],1)
            self.assertFalse(one["packet"]["publication_allowed"])
            self.assertNotIn("PRIVATE",str(one))
            receipt={"record_hash":one["packet"]["record_hash"]}
            w.set_world_fact(STATE_KEY,receipt["record_hash"])
            w.append_narrative_entry(kind=RECEIPT_KIND,actor="StoryDirector",
                location_id="offscreen_macro:treaties",
                text=json.dumps(receipt,sort_keys=True))
            self.assertIsNone(scan_session(session,scope="synthetic"))
            self.assertIsNotNone(planet.treaties.propose(c,a,names,tick=0))
            self.assertIsNotNone(planet.treaties.answer(a,True,tick=0))
            publishing.publish_state(macro._context.bus,planet,"Diagnostic generation 0")
            two=scan_session(session,scope="synthetic")
            self.assertIsNotNone(two)
            self.assertNotEqual(one["packet"]["record_hash"],
                                two["packet"]["record_hash"])
            self.assertEqual(one["packet"]["record_hash"],
                             two["packet"]["previous_hash"])
        finally:
            macro.close()


    def test_native_public_treaty_record_and_private_crisis_have_separate_channels(self):
        from examples.deep_time import crises
        from examples.deep_time.world import publishing
        from core.turns import digest
        w=self.world()
        macro=MacroBinding(w,minutes_per_cycle=60,scope="synthetic",treaties_enabled=True)
        notice=NoticeBinding(w,[Channel(S,R,30),Channel("integration-test-granary-official",U,45)],
            scope="synthetic")
        other=None
        restored=None
        try:
            planet=macro._context.planet
            polity,partner,third=sorted(planet.civ.polities)
            # Reviewed diagnostic setup through the actual native treaty
            # ledger. Not a claim that the fixture model authored a treaty.
            names={k:p.name for k,p in planet.civ.polities.items()}
            t=planet.treaties
            self.assertIsNotNone(t.propose(polity,partner,names,tick=0))
            self.assertIsNotNone(t.answer(partner,True,tick=0))
            self.assertIsNotNone(t.propose(third,polity,names,tick=0))
            people=planet.civ.polities[polity]
            people.food_ratio=0.6
            publishing.publish_state(macro._context.bus,planet,"Diagnostic generation 0")
            p=macro.polity_crisis_review(polity,scope="synthetic")
            original=crises.polity_crises(planet,polity,[],{})
            self.assertEqual(p["packet"]["crises"],[{k:c[k] for k in
                ("kind","title","detail","turns","where")} for c in original
                if c["kind"] in ("famine","unrest")])
            self.assertTrue(any(c["kind"]=="famine" for c in p["packet"]["crises"]))
            with self.assertRaises(ValueError):
                macro.dispatch_polity_crisis(notice,p,polity=polity,sender=S,recipient=R,
                    authorized_sender="integration-test-granary-official",scope="synthetic")
            with self.assertRaises(ValueError):
                macro.dispatch_polity_crisis(notice,p,polity=partner,sender=S,recipient=R,
                    authorized_sender=S,scope="synthetic")
            macro.public_treaty_report(notice,sender=S,recipient=R)
            macro.dispatch_polity_crisis(notice,p,polity=polity,sender="integration-test-granary-official",
                recipient=U,authorized_sender="integration-test-granary-official",scope="synthetic")
            self.assertEqual(notice.received(R),"")
            self.assertEqual(notice.received(U),"")
            w.advance_clock(15)
            saved=json.loads(json.dumps({"world":w.to_dict(),"macro":macro.snapshot(),
                "notice":notice.snapshot()},allow_nan=False))
            fresh=self.world(); fresh.load_dict(saved["world"])
            with self.assertRaisesRegex(ValueError,"treaty profile mismatch"):
                MacroBinding.restore(fresh,saved["macro"]|{"treaties_enabled":False},scope="synthetic")
            restored=MacroBinding.restore(fresh,saved["macro"],scope="synthetic")
            self.assertTrue(restored.treaties_enabled)
            self.assertEqual(restored._context.planet.treaties.get_state(),t.get_state())
            other=NoticeBinding.restore(fresh,saved["notice"],scope="synthetic")
            fresh.advance_clock(15)
            public=other.received(R)
            self.assertIn("historical_public_treaty_record",public)
            self.assertIn(names[polity],public)
            self.assertIn(names[partner],public)
            self.assertNotIn(names[third],public)
            self.assertNotIn("pending",public)
            self.assertNotIn("famine",public)
            self.assertEqual(other.received(U),"")
            fresh.advance_clock(15)
            private=other.received(U)
            self.assertIn("historical_polity_crisis_report",private)
            self.assertIn("famine",private)
            self.assertNotIn("embargoes",private)
            self.assertNotIn(names[partner],private)
            self.assertEqual(notice.received(R),"")
            self.assertEqual(notice.received(U),"")
            # A historical source cannot be re-dispatched as a fresh review
            # after time advances. Existing delivered report remains intact.
            fresh.advance_clock(15)
            restored.sync()
            with self.assertRaises(ValueError):
                restored.dispatch_polity_crisis(other,p,polity=polity,
                    sender="integration-test-granary-official",recipient=U,
                    authorized_sender="integration-test-granary-official",scope="synthetic")
            self.assertEqual(other.received(U),private)
        finally:
            if other: other.close()
            if restored: restored.close()
            notice.close()
            macro.close()


    def test_existing_macro_profile_does_not_silently_enable_treaties(self):
        w=self.world()
        macro=MacroBinding(w,minutes_per_cycle=60,scope="synthetic")
        notice=NoticeBinding(w,[Channel(S,R,30)],scope="synthetic")
        restored=None
        try:
            self.assertFalse(macro.treaties_enabled)
            with self.assertRaisesRegex(ValueError,"not enabled"):
                macro.public_treaty_report(notice,sender=S,recipient=R)
            # Backward compatibility: old save has no new optional flag.
            packet=macro.snapshot()
            packet.pop("treaties_enabled")
            with self.assertRaisesRegex(ValueError,"treaty profile mismatch"):
                MacroBinding.restore(w,packet|{"treaties_enabled":True},scope="synthetic")
            restored=MacroBinding.restore(w,packet,scope="synthetic")
            self.assertFalse(restored.treaties_enabled)
            self.assertIsNone(restored._context.planet.treaties)
        finally:
            if restored: restored.close()
            notice.close()
            macro.close()


    def test_native_macro_comparison_does_not_ignore_restored_world_changes(self):
        from integrations.adventure_macro import compare_saved_macro
        import copy
        w=self.world()
        macro=MacroBinding(w,minutes_per_cycle=60,scope="synthetic")
        restored=None
        try:
            w.advance_clock(60)
            macro.sync()
            saved=macro.snapshot()
            fresh=self.world()
            fresh.load_dict(w.to_dict())
            restored=MacroBinding.restore(fresh,saved,scope="synthetic")
            roundtrip=restored.snapshot()
            self.assertIsNone(compare_saved_macro(saved,roundtrip))
            self.assertIsNone(compare_saved_macro(saved,restored.snapshot()))
            self.assertIsNone(compare_saved_macro(saved,macro.snapshot()))
            native=json.loads(saved["native_checkpoint_json"])
            reordered=copy.deepcopy(saved)
            reordered["native_checkpoint_json"]=json.dumps(native,sort_keys=True)
            self.assertIsNone(compare_saved_macro(saved,reordered))
            gm=next(iter(native["game_masters"].values()))
            gm["component_info"]={"diagnostic":"inspection only"}
            reordered["native_checkpoint_json"]=json.dumps(native)
            self.assertIsNone(compare_saved_macro(saved,reordered))
            gm["components"]["context_components"]["__next_acting__"]["world"]["seed"]=999
            reordered["native_checkpoint_json"]=json.dumps(native)
            self.assertTrue(compare_saved_macro(saved,reordered).endswith(".world.seed"))
            self.assertEqual(compare_saved_macro(saved,saved|{"cycle":2}),"macro.cycle")
        finally:
            if restored: restored.close()
            macro.close()


    def test_reviewed_diagnostic_polities_use_native_economy_and_restore(self):
        from test_canon_migration_economy import inputs
        from integrations.canon_migration_economy import review_macro_profile
        from integrations.adventure_macro import compare_saved_macro
        c,g,e,d=inputs()
        profile=review_macro_profile(c,g,e,decisions=d,reviewer="fixture")
        specs=profile["packet"]["polity_specs"]
        w=self.world()
        macro=MacroBinding(w,minutes_per_cycle=60,scope="synthetic",polity_specs=specs,
            treaties_enabled=True)
        restored=None
        fresh=None
        try:
            civ=macro._context.planet.civ
            self.assertEqual(set(civ.polities),{"crown","league"})
            self.assertEqual(civ.stock("crown","grain"),20.0)
            self.assertEqual(civ.stock("league","grain"),21.0)
            self.assertEqual(civ.polities["crown"].population,5.0)
            self.assertEqual(civ.polities["league"].population,6.0)
            self.assertNotIn("Amber folk",{a.name for a in macro._sim.entities})
            w.advance_clock(60)
            self.assertEqual(macro.sync(),1)
            self.assertTrue(civ.ledger.is_conserved())
            before=macro.snapshot()
            fresh=self.world()
            fresh.load_dict(w.to_dict())
            restored=MacroBinding.restore(fresh,before,scope="synthetic")
            self.assertEqual(set(restored._context.planet.civ.polities),{"crown","league"})
            self.assertIsNone(compare_saved_macro(before,restored.snapshot()))
            w.advance_clock(60)
            fresh.advance_clock(60)
            self.assertEqual(macro.sync(),1)
            self.assertEqual(restored.sync(),1)
            self.assertEqual(macro.director_state(),restored.director_state())
            self.assertTrue(restored._context.planet.civ.ledger.is_conserved())
            with self.assertRaises(ValueError):
                MacroBinding(w,minutes_per_cycle=60,scope="synthetic",
                    polity_specs=[specs[0]|{"allocation":{"not_a_recipe":1.0}}])
        finally:
            if restored: restored.close()
            if fresh: fresh.bus.close()
            macro.close()
            w.bus.close()
