"""Exact-source selection and opt-in policy without native dependencies."""
import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from core.turns import digest
from local_web.store import Store,Conflict
from local_web import source_direction
from integrations.adventure_history_selection import material,validate
from local_web.astra_narrator import _plan

def turn(i):
    def event(n,kind,text):
        return {"id":n,"kind":kind,"actor":"Hero","location_id":"gate",
                "clock":str(i),"tick":i,"text":text}
    p={"scope":"synthetic","run_id":"integration-test-history-selection","viewer":"Hero",
        "minute":i*5,"revision":i,
        "action":event(2*i-1,"player_action","Chosen action "+str(i)),
        "consequences":[event(2*i,"scene_resolution","Reviewed event "+str(i))]}
    return {"packet":p,"hash":digest(p)}

def context():
    p={"scope":"synthetic","turn":turn(4),"prior":[turn(i) for i in range(1,4)]}
    return {"packet":p,"hash":digest(p)}

def seal(p):
    return {"packet":p,"hash":digest(p)}

def selection(ctx):
    old=ctx["packet"]["prior"][0]["packet"]["consequences"][0]
    new=ctx["packet"]["prior"][-1]["packet"]["consequences"][0]
    return seal({"scope":"synthetic","context_hash":ctx["hash"],"method":"talemate-perspective-recall-v1",
        "budget":2048,"recent":[{"id":new["id"],"hash":digest(new)}],
        "recalled":[{"id":old["id"],"hash":digest(old)}],"total_sources":6})

class HistorySelectionTests(unittest.TestCase):
    def test_exact_past_material_and_prompt(self):
        ctx=context();receipt=selection(ctx)
        m=material(ctx,receipt)
        self.assertEqual(m["selected_sources"],2)
        self.assertEqual(m["recalled"][0]["text"],"Reviewed event 1")
        self.assertEqual(m["recent"][0]["text"],"Reviewed event 3")
        plan={"context_hash":ctx["hash"],"mode":"investigation","beats":[{"id":8,"emphasis":"sensory"}],"history":receipt}
        prompt=_plan(ctx,source_plan=plan)[-1]
        self.assertIn("Reviewed event 1",prompt)
        self.assertNotIn("Reviewed event 2",prompt)
        self.assertIn("Reviewed event 4",prompt)
        self.assertEqual(_plan(ctx,source_plan=copy.deepcopy(plan))[-1],prompt)
        for group in ("recent","recalled"):
            changed=copy.deepcopy(receipt["packet"]);changed[group][0]["hash"]="changed"
            with self.assertRaises(ValueError):validate(ctx,seal(changed))
        current=ctx["packet"]["turn"]["packet"]["consequences"][0]
        changed=receipt["packet"]|{"recent":[{"id":current["id"],"hash":digest(current)}]}
        with self.assertRaises(ValueError):validate(ctx,seal(changed))
        changed=receipt["packet"]|{"recent":receipt["packet"]["recalled"]}
        with self.assertRaises(ValueError):validate(ctx,seal(changed))

    def test_planner_cannot_replace_native_receipt(self):
        ctx=context();receipt=selection(ctx)
        plan={"context_hash":ctx["hash"],"mode":"investigation","beats":[{"id":8,"emphasis":"sensory"}]}
        with patch("local_web.native_planner.model_json",return_value=copy.deepcopy(plan)) as model:
            self.assertEqual(source_direction.propose(ctx,model=None,history=receipt),plan|{"history":receipt})
            self.assertEqual(model.call_args.args[2]["prior"],material(ctx,receipt))
        with patch("local_web.native_planner.model_json",return_value=plan|{"history":receipt}):
            with self.assertRaises(ValueError):source_direction.propose(ctx,model=None,history=receipt)

    def test_persistent_configuration_cannot_silently_change(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/"chat.sqlite3")
            s.enable_native();s.enable_quality()
            config={"python":"fixture","embedding":None}
            with self.assertRaises(Conflict):source_direction.configure_history(s,config)
            source_direction.enable(s)
            source_direction.configure_history(s,config)
            source_direction.configure_history(Store(s.path),config)
            for changed in (None,config|{"embedding":"other"}):
                with self.assertRaises(Conflict):source_direction.configure_history(s,changed)
            with self.assertRaises(Conflict):source_direction.require_history({},config)
            with self.assertRaises(Conflict):
                source_direction.require_history({"history":selection(context())},config)


    def test_virtualenv_interpreter_symlink_is_preserved(self):
        import sys
        with tempfile.TemporaryDirectory() as d:
            python=Path(d)/"python"
            try:python.symlink_to(sys.executable)
            except OSError:self.skipTest("Symlinks not available on this platform")
            self.assertEqual(source_direction.history_config(python)["python"],str(python.absolute()))
            self.assertNotEqual(python.absolute(),python.resolve())
