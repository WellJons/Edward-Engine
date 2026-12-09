import unittest

from core.context import (ContextError, compile_director_context,
                          compile_actor_context, validate_intent, ordered_manifest)


def fixture():
    source = {'id':'s1','rank':1,'hash':'h1'}
    scene = {'id':'scene-test','revision':1,
             'source_manifest':{'status':'ready','manifest_hash':'m','sources':[source]},
             'events':[{'id':1,'text':'A guard arrives'}]}
    payload = {'id':'s1','hash':'h1','title':'Method','body':'Player controls own actions.'}
    return scene, [payload]


class ContextTests(unittest.TestCase):
    def test_hash_is_stable(self):
        scene, sources = fixture()
        self.assertEqual(compile_director_context(scene,sources,'Speak')['hash'],
                         compile_director_context(scene,sources,'Speak')['hash'])

    def test_no_truncation(self):
        scene,sources = fixture()
        with self.assertRaises(ContextError):
            compile_director_context(scene,sources,'Speak',limit=10)

    def test_missing_source(self):
        scene,sources = fixture()
        with self.assertRaises(ContextError):
            compile_director_context(scene,[],'Speak')

    def test_bad_source_hash(self):
        scene,sources = fixture()
        sources[0]['hash']='old'
        with self.assertRaises(ContextError):
            compile_director_context(scene,sources,'Speak')

    def test_manifest_order(self):
        scene,_ = fixture()
        manifest=scene['source_manifest']
        manifest['sources'].insert(0,{'id':'s2','hash':'h2','rank':5})
        self.assertEqual(['s1','s2'],[x['id'] for x in ordered_manifest(manifest)])

    def test_no_foreign_observation(self):
        with self.assertRaises(ContextError):
            compile_actor_context('a',{'actor':'a','allowed_intents':['observe']},
                                  [{'observer':'b','text':'secret'}])

    def test_intent_cannot_claim_outcome(self):
        ctx=compile_actor_context('a',{'actor':'a','allowed_intents':['gesture']},[])
        intent={'actor':'a','intent':'gesture','description':'Wave','context_hash':ctx['hash']}
        self.assertEqual(intent,validate_intent(intent,ctx))
        with self.assertRaises(ContextError):
            validate_intent(intent|{'outcome':'Everyone obeyed'},ctx)
        with self.assertRaises(ContextError):
            validate_intent(intent|{'intent':'communicate'},ctx)

    def test_actor_identity(self):
        with self.assertRaises(ContextError):
            compile_actor_context('a',{'actor':'b','allowed_intents':['observe']},[])


if __name__ == '__main__':
    unittest.main()
