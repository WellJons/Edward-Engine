"""Notion-backed native NPC assembly integration tests."""
import unittest

from test_canon_migration_plan import fixture_inputs,notion_profile_receipt
from integrations.canon_migration_plan import prepare_plan
from integrations.adventure_migration_assembly import assemble


class NotionNativeAssemblyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import examples.adventure.world_ledger
        except ModuleNotFoundError as exc:
            raise unittest.SkipTest("Optional Concordia Adventure stack is installed by the native foundation workflow") from exc

    def test_exact_notion_profile_receipt_seeds_original_native_npc_fields(self):
        args,placements=fixture_inputs(notion_boundary=True)
        capture,identities,geography,routes,physical=args
        profiles=notion_profile_receipt(capture,identities)
        plan=prepare_plan(*args,placements=placements,reviewer="fixture",notion_profiles=profiles)
        world,guard,resources=assemble(capture,identities,geography,routes,physical,plan,
            scope="synthetic",notion_profiles=profiles)
        try:
            seed=plan["packet"]["seeds"][0]
            npc=world.get_npc(seed["native_name"])
            self.assertEqual(npc.role_summary,"Notion canonical role")
            self.assertEqual(npc.goal,"Notion canonical goal")
            self.assertIn("Notion canonical voice",npc.traits)
            self.assertIn("Notion knowledge boundary",npc.traits)
            self.assertNotIn("Fixture traits n1",npc.traits)
            self.assertNotIn("Stale Notion location",npc.traits)
            self.assertNotIn("Stale Notion status",npc.traits)
            self.assertNotIn("Stale Notion condition",npc.traits)
            self.assertEqual(npc.location_id,seed["location"])
            self.assertTrue(any("Notion emotional memory" in m for m in npc.formative_memories))
            self.assertEqual(world.clock_minutes,0)
            self.assertFalse(world.to_dict()["narrative_log"])
        finally:
            guard.close()
            resources.close()
            world.bus.close()

    def test_notion_plan_cannot_be_assembled_without_its_receipt(self):
        args,placements=fixture_inputs(notion_boundary=True)
        capture,identities,geography,routes,physical=args
        profiles=notion_profile_receipt(capture,identities)
        plan=prepare_plan(*args,placements=placements,reviewer="fixture",notion_profiles=profiles)
        with self.assertRaises(ValueError):
            assemble(capture,identities,geography,routes,physical,plan,scope="synthetic")


if __name__=="__main__":
    unittest.main()
