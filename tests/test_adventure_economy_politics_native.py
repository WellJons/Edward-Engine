"""Native WARM economy and political order -> actual logistical impact.

Economic and political effects are different decisions; do not pretend
a coup or decree automatically moves food, kills troops or changes prices.
"""
import copy
import os
import unittest


@unittest.skipUnless(os.environ.get("EDWARD_REQUIRE_NATIVE_ECONOMY")=="1",
                     "Requires pinned Concordia native Adventure runtime")
class NativeEconomicPoliticsTests(unittest.TestCase):
    def test_native_actor_personally_chooses_trade_and_original_stock_is_conserved(self):
        from examples.adventure.runner import RichLocalMockModel
        from examples.adventure.story_state import Storylet
        from examples.adventure.world_ledger import NpcTier
        from scripts.native_session_rehearsal import initial,factory,snapshot,close
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_economic_initiative import opportunities,stage

        class TradeModel(RichLocalMockModel):
            def sample_text(self,prompt,**kwargs):
                if "EXECUTE diagnostic_trade_exchange" in prompt:
                    return "EXECUTE diagnostic_trade_exchange"
                return super().sample_text(prompt,**kwargs)

        session=initial([],model=TradeModel())
        fork=None
        try:
            sim,res,_,_,_=session
            w=sim.ledger
            sim.roster.rehydrate_from_cold("Oren",target_tier=NpcTier.WARM)
            loc="watch_house"
            source="site:watch_house:granary"
            target="site:watch_house:reserve"
            res.ledger.deposit(source,"grain",5)
            res.ledger.deposit(target,"grain",1)
            key="edward.offscreen.diagnostic_trade"
            w.set_world_fact(key,"uncommitted")
            beat=Storylet(id="diagnostic_trade_exchange",trigger="warm",
                once=True,tags=["edward-offscreen"],
                beat="Weigh a local grain exchange for the reserve.",
                preconditions=[{"npc_present":"Oren"},{"location_is":loc},
                               {"fact_is":[key,"uncommitted"]},
                               {"stock_at_least":[source,"grain",3]}],
                effects=[{"set_fact":[key,"exchanged"]},
                         {"edward_transfer":[source,target,"grain",3]}])
            w.story.storylets[beat.id]=beat
            # Deliberately omit a stock predicate from four earlier/high
            # priority authored offers. Availability must still be checked
            # before they occupy the original native four-choice window.
            for i in range(4):
                bad_key=f"edward.offscreen.unfunded_trade_{i}"
                w.set_world_fact(bad_key,"uncommitted")
                bad=Storylet(id=f"unfunded_trade_{i}",trigger="warm",
                    once=True,tags=["edward-offscreen"],weight=100,
                    beat="A trade whose stock is unavailable.",
                    preconditions=[{"npc_present":"Oren"},{"location_is":loc},
                                   {"fact_is":[bad_key,"uncommitted"]}],
                    effects=[{"set_fact":[bad_key,"exchanged"]},
                             {"edward_transfer":[source,target,"grain",99]}])
                w.story.storylets[bad.id]=bad
            move=w.director.choose_warm_move(w.get_npc("Oren"))
            self.assertIn(beat.id,[ident for ident,_ in move.offered])
            self.assertFalse(any(ident.startswith("unfunded_trade_") for ident,_ in move.offered))
            self.assertIn("Proposed quantity: 3 grain.",move.call_to_action)
            self.assertEqual(5,res.ledger.stock(source,"grain"))
            offered=opportunities(sim,scope="synthetic")
            trade=next(x for x in offered if x["actor"]=="Oren")
            self.assertIn("local_transfer",trade["kinds"])
            before=snapshot(session); original=copy.deepcopy(before)
            candidate=stage(before,actor="Oren",offers_hash=trade["offers_hash"],
                reviewer="Independent native stock and choice consequence review",
                scope="synthetic",factory=lambda:factory([],model=TradeModel()))["packet"]
            self.assertFalse(candidate["publication_allowed"])
            self.assertEqual(0,candidate["step"]["human_steps"])
            self.assertEqual(before,original)
            self.assertEqual(5,res.ledger.stock(source,"grain"))
            self.assertEqual(1,res.ledger.stock(target,"grain"))
            self.assertEqual(1,len(candidate["economic_receipts"]))
            self.assertEqual(3,candidate["economic_receipts"][0]["quantity"])
            fork=restore(candidate["candidate"]["packet"]["world"],
                factory=lambda:factory([],model=TradeModel()),scope="synthetic")
            fw,stock=fork[0].ledger,fork[1].ledger
            self.assertEqual(2,stock.stock(source,"grain"))
            self.assertEqual(4,stock.stock(target,"grain"))
            self.assertTrue(stock.is_conserved())
            self.assertEqual(1,fw.story.fired.get(beat.id,0))
            self.assertNotIn("diagnostic_trade_exchange",str(
                fork[0].observation_queue.get_all().get(fw.player_name,())))
        finally:
            if fork is not None: close(fork)
            close(session)

    def test_guarded_political_road_close_blocks_future_cargo_and_has_no_fake_losses(self):
        from concordia.contrib.components.game_master.stock_flow_ledger import Link
        from examples.adventure.story_state import Storylet
        from examples.adventure.world_ledger import NpcTier
        from scripts.native_session_rehearsal import initial,factory,snapshot,close
        from integrations.adventure_checkpoint import restore
        from integrations.adventure_political_fallout import impacts,stage

        session=initial([])
        fork=None
        try:
            sim,res,routes,_,_=session
            w=sim.ledger
            sim.roster.rehydrate_from_cold("Oren",target_tier=NpcTier.WARM)
            source="site:watch_house:granary"
            dest="site:storehouse:reserve"
            res.ledger.deposit(source,"grain",5)
            res.ledger.deposit(dest,"grain",1)
            link="diagnostic_ferry_grain"
            res.ledger.add_link(Link(link,source,dest,"grain",capacity=4,latency=4))
            origin,target="watch_house","storehouse"
            self.assertTrue(routes.routes[(origin,target)].open)
            asset="road_watch_house_storehouse"
            fac=w.story.factions["ferrymen"]
            if asset not in fac.assets:
                fac.assets.append(asset)
            w.set_world_fact("edward.offscreen.mandate.ferrymen."+asset,"Oren")
            key="edward.offscreen.diagnostic_road_order"
            w.set_world_fact(key,"open")
            beat=Storylet(id="diagnostic_political_road_close",trigger="warm",
                once=True,tags=["edward-offscreen"],
                beat="Choose whether to close the route for local control.",
                preconditions=[{"npc_present":"Oren"},{"location_is":origin},
                    {"mandate_is":["ferrymen",asset,"Oren"]},
                    {"fact_is":[key,"open"]}],
                effects=[{"set_fact":[key,"closed"]},
                    {"edward_road_order":["ferrymen",origin,target,True,False]}])
            w.story.storylets[beat.id]=beat
            native=w.director.choose_warm_move(w.get_npc("Oren"))
            self.assertEqual(beat.id,native.storylet.id)
            result=routes.resolve_warm(w.director,"Oren",native,
                "EXECUTE "+beat.id,origin)
            self.assertTrue(result)
            self.assertFalse(routes.routes[(origin,target)].open)
            self.assertEqual(5,res.ledger.stock(source,"grain"))
            self.assertEqual(1,res.ledger.stock(dest,"grain"))
            found=impacts(session,scope="synthetic")
            self.assertEqual(1,len(found))
            self.assertEqual(link,found[0]["native_cargo_links"][0]["name"])
            self.assertEqual(5,found[0]["native_cargo_links"][0]["source_stock"])
            self.assertFalse(found[0]["native_cargo_links"][0]["dispatch_available"])
            self.assertEqual([],found[0]["formation_journeys"])
            self.assertFalse(found[0]["after"])
            self.assertEqual("dispatch eligibility only; no assumed losses",
                             found[0]["economic_note"])
            base=snapshot(session)
            retained=copy.deepcopy(base)
            review=stage(base,source_id=found[0]["source_id"],
                source_hash=found[0]["source_hash"],
                reviewer="Independent verified native political route and supply impact",
                scope="synthetic")["packet"]
            self.assertFalse(review["publication_allowed"])
            self.assertEqual(base,retained)
            fork=restore(review["world"],factory=lambda:factory([]),scope="synthetic")
            self.assertFalse(fork[2].routes[(origin,target)].open)
            self.assertEqual(5,fork[1].ledger.stock(source,"grain"))
            self.assertEqual(1,fork[1].ledger.stock(dest,"grain"))
            self.assertEqual([],impacts(fork,scope="synthetic"))
            self.assertTrue(fork[1].ledger.is_conserved())
        finally:
            if fork is not None: close(fork)
            close(session)


if __name__=="__main__":
    unittest.main()
