"""Review and durable summary boundaries, no native or model dependency."""
import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from core.turns import digest
from integrations.adventure_reviewed_summaries import reviewed,validate
from integrations.adventure_history_selection import material
from local_web import reviewed_summary_catalog as catalog
from local_web.source_direction import require_catalog
from local_web.store import Store,Conflict

def context(n=5):
    turns=[]
    for i in range(1,n+1):
        def event(j,kind,text):
            return {"id":j,"kind":kind,"actor":"Hero","location_id":"gate",
                "clock":str(i),"tick":i,"text":text}
        p={"scope":"synthetic","run_id":"integration-test-reviewed-summaries","viewer":"Hero",
            "minute":i*5,"revision":i,
            "action":event(2*i-1,"player_action","Inspect the old crossing and check the gate in detail."),
            "consequences":[event(2*i,"scene_resolution","The old gate remains intact at the crossing.")]}
        turns.append({"packet":p,"hash":digest(p)})
    p={"scope":"synthetic","turn":turns[-1],"prior":turns[:-1]}
    return {"packet":p,"hash":digest(p)}

KW={"reviewer":"fixture reviewer","reason":"Reviewed the exact original sources in this span.","attest":True}

class ReviewedSummariesTests(unittest.TestCase):
    def test_exact_dependencies_and_coverage(self):
        ctx=context()
        first=reviewed(ctx,1,2,text="The gate was inspected and remains intact.",**KW)
        second=reviewed(ctx,3,3,text="Another inspection confirmed the gate was intact.",**KW)
        top=reviewed(ctx,1,3,text="Repeated inspections confirmed the intact gate.",children=[first["hash"],second["hash"]],**KW)
        records=[first,second,top]
        self.assertEqual(len(validate(ctx,records)),3)
        self.assertEqual(len(validate(context(6),records)),3)
        for bad in ([first,top],[first,first],[second,first]):
            with self.assertRaises(ValueError):validate(ctx,bad)
        bad=copy.deepcopy(records);bad[0]["packet"]["viewer"]="Stranger";bad[0]["hash"]=digest(bad[0]["packet"])
        with self.assertRaises(ValueError):validate(ctx,bad)
        with self.assertRaises(ValueError):reviewed(ctx,1,5,text="Future",**KW)
        with self.assertRaises(ValueError):reviewed(ctx,1,2,text="Unreviewed",**(KW|{"attest":False}))
        p={"scope":"synthetic","context_hash":ctx["hash"],"method":"talemate-layered-v1",
           "budget":2048,"recent":[],"recalled":[],"total_sources":8,"summary_catalog":records,
           "summaries":[top["hash"]]}
        m=material(ctx,{"packet":p,"hash":digest(p)})
        self.assertEqual(m["represented_sources"],6)
        self.assertEqual(m["summaries"][0]["text"],top["packet"]["text"])
        bad=p|{"summaries":[first["hash"],top["hash"]]}
        with self.assertRaises(ValueError):material(ctx,{"packet":bad,"hash":digest(bad)})
        old=ctx["packet"]["prior"][0]["packet"]["action"]
        bad=p|{"recent":[{"id":old["id"],"hash":digest(old)}]}
        with self.assertRaises(ValueError):material(ctx,{"packet":bad,"hash":digest(bad)})
    def test_catalog_append_only_and_exact_plan_snapshot(self):
        ctx=context()
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/"chat.sqlite3")
            with self.assertRaises(Conflict):catalog.export(s,1,1)
            with patch.object(catalog,"_head",return_value=("head",ctx)) as head:
                package=catalog.export(s,1,1)
                with self.assertRaises(ValueError):catalog.accept(s,package,text="Intact gate.",**(KW|{"attest":False}))
                first=catalog.accept(s,package,text="Intact gate.",**KW)
                with self.assertRaises(Conflict):catalog.accept(s,package,text="Intact gate.",**KW)
                s=Store(s.path)
                self.assertEqual(catalog.for_context(s,ctx),[first])
                package=catalog.export(s,2,2)
                head.return_value=("changed",ctx)
                with self.assertRaises(Conflict):catalog.accept(s,package,text="Intact gate again.",**KW)
                head.return_value=("head",ctx)
                second=catalog.accept(s,package,text="Intact gate again.",**KW)
                with s.db() as c:
                    require_catalog(c,{"history":{"packet":{"summary_catalog":[first]}}})
                    with self.assertRaises(Conflict):require_catalog(c,{"history":{"packet":{"summary_catalog":[first]}}},exact=True)
                    require_catalog(c,{"history":{"packet":{"summary_catalog":[first,second]}}},exact=True)
                    with self.assertRaises(Conflict):require_catalog(c,{"history":{"packet":{"summary_catalog":[second]}}})
