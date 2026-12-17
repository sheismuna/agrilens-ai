import json
import unittest
from unittest.mock import Mock
from farmer_preview import LANGUAGES, NAMES, HEALTHY, message, preview
from bedrock_language_draft import draft, request


def result(code):
    return dict(status='likely' if code else 'uncertain',disease_code=code)


class FarmerPreviewTests(unittest.TestCase):
    def test_language_matrix(self):
        self.assertEqual(set(LANGUAGES),{'en','pcm','ha','yo','ig'})
        for code in [*NAMES,HEALTHY,None]:
            value=preview([result(None),result(code)])
            self.assertEqual(value['disease_code'],code)
            self.assertTrue(value['review_required'])
            self.assertFalse(value['release_approved'])
            for lang in LANGUAGES:
                text=value['messages'][lang]
                self.assertTrue(text['action'] and text['title'])
                if code in NAMES:
                    self.assertIn(NAMES[code],text['title'])
                    self.assertTrue(text['description'])

    def test_conflicts_and_deferred_results(self):
        for prior,primary in [(HEALTHY,'Corn_Common_Rust'),(HEALTHY,None),(None,'other')]:
            value=preview([result(prior),result(primary)])
            self.assertIsNone(value['disease_code'])
            self.assertEqual(value['messages']['en'],message(None,'en'))

    def test_text_only_and_routing(self):
        env={'AGRILENS_BEDROCK_MODEL':'base','AGRILENS_BEDROCK_MODEL_HA':'test'}
        self.assertEqual(request(HEALTHY,'ha',env)['modelId'],'test')
        client=Mock()
        client.converse.return_value=dict(stopReason='end_turn',output={'message':{'content':[
            {'text':json.dumps(message('Corn_Common_Rust','ig'))}]}})
        r=draft(client,'Corn_Common_Rust','ig',env)
        self.assertFalse(r['release_approved'])
        self.assertEqual(r['model_id'],'base')
        block=client.converse.call_args.kwargs['messages'][0]['content'][0]
        self.assertEqual(list(block),['text'])
        self.assertNotIn('image_base64',block['text'])

    def test_block_invalid_response(self):
        env={'AGRILENS_BEDROCK_MODEL':'base'}
        client=Mock()
        client.converse.return_value=dict(stopReason='end_turn',output={'message':{'content':[
            {'text':json.dumps(message('Corn_Common_Rust','ha'))}]}})
        with self.assertRaises(ValueError):
            draft(client,'Corn_Gray_Leaf_Spot','ha',env)
        with self.assertRaises(ValueError):
            request(HEALTHY,'ha',{})
        with self.assertRaises(ValueError):
            request('illegal','en',env)
