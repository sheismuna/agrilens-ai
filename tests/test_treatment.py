import json
import unittest
from datetime import date
from unittest.mock import Mock

from farmer_preview import HEALTHY, LANGUAGES, NAMES, preview
from treatment import CATALOGUE, Guidance, label_record


CODE = 'Corn_Gray_Leaf_Spot'
TODAY = date(2026,12,15)
BEDROCK = dict(AGRILENS_EXPLAIN='bedrock', AGRILENS_BEDROCK_MODEL='test-model',
               AGRILENS_BEDROCK_MODEL_HA='test-ha')
# Fictional metadata for unit tests only. No real label or network requests.
FIXTURE = dict(country='NG', crop='maize', disease_code=CODE, label_disease_code=CODE,
    type='fungicide', status='registered', agronomist_approved=True, release_approved=True,
    reviewer='synthetic', reviewed='2026-10-01', review_until='2027-01-01',
    registration_until='2027-02-01', registration_url='https://nafdac.gov.ng/fictional-test',
    label_url='https://example.invalid/test.pdf', product='Fictional Example',
    active_ingredients=['FictionalIngredient'], nafdac_number='TEST-123')


def assessment(primary=CODE, secondary=CODE):
    results = [dict(status='likely' if code else 'uncertain', disease_code=code)
               for code in (secondary, primary)]
    return dict(farmer=preview(results), results=results, private='photo-secret')


def response(order):
    return dict(stopReason='end_turn', output=dict(message=dict(content=[dict(text=json.dumps(order))])))


class GuidanceTests(unittest.TestCase):
    def test_diseases_and_languages(self):
        service = Guidance(env={})
        for code in NAMES:
            value = service.for_result(assessment(code,code),'en')
            self.assertIsNone(value['label'])
            self.assertEqual(set(value['messages']),set(LANGUAGES))
            for lang, msg in value['messages'].items():
                self.assertEqual(msg['source'],'local')
                self.assertTrue(msg['prevention'])
                self.assertEqual(msg['treatment'],CATALOGUE['copy'][lang]['withheld'])

    def test_no_guidance_or_calls_when_uncertain_healthy_or_conflict(self):
        client = Mock()
        service = Guidance(env=BEDROCK, client=client)
        for args in [(None,None),(None,CODE),(HEALTHY,HEALTHY),(CODE,'Corn_Common_Rust')]:
            self.assertIsNone(service.for_result(assessment(*args),'en'))
        client.converse.assert_not_called()

    def test_bad_records_fail_closed(self):
        for field, value in dict(country='GH',crop='wheat',status='suspended',
                disease_code='Corn_Common_Rust',label_disease_code='Corn_Common_Rust',
                type='other',agronomist_approved='yes',release_approved=False,
                reviewer=' ',reviewed='2027-01-01',review_until=TODAY.isoformat(),
                registration_until='2026-10-14',nafdac_number='',
                label_url='http://example.invalid/path',registration_url='https://nafdac.gov.ng.invalid/test',
                active_ingredients=['Untrusted text 5ml']).items():
            with self.subTest(field=field):
                self.assertIsNone(label_record({**FIXTURE,field:value},CODE,TODAY))
        for field in FIXTURE:
            bad = FIXTURE.copy()
            del bad[field]
            self.assertIsNone(label_record(bad,CODE,TODAY),field)

    def test_label_gate_and_expiry(self):
        env = dict(AGRILENS_NG_LABELS='enabled')
        data = dict(CATALOGUE, products=[FIXTURE])
        service = Guidance(data,env=env)
        self.assertIsNone(Guidance(data,env={}).for_result(assessment(),'en',today=TODAY)['label'])
        self.assertIsNone(service.for_result(assessment(CODE,None),'en',today=TODAY)['label'])
        self.assertIsNone(service.for_result(assessment(),'en',today=date(2027,1,1))['label'])
        for lang in LANGUAGES:
            value = service.for_result(assessment(),lang,today=TODAY)
            self.assertEqual(value['label']['ingredients'],FIXTURE['active_ingredients'])
            self.assertNotIn('reviewer',json.dumps(value))
            self.assertEqual(value['messages'][lang]['treatment'],data['copy'][lang]['label'])
        data['products'].append(FIXTURE)
        self.assertIsNone(service.for_result(assessment(),'en',today=TODAY)['label'])

    def test_bedrock_plan_language_privacy_and_cache(self):
        client = Mock()
        client.converse.return_value = response(['cause','symptom','caution'])
        service = Guidance(dict(CATALOGUE,products=[FIXTURE]),
                           env=dict(BEDROCK, AGRILENS_NG_LABELS='enabled'),client=client)
        for _ in range(2):
            value = service.for_result(assessment(),'ha',today=TODAY)
            self.assertEqual(value['messages']['ha']['source'],'bedrock_composed')
            self.assertEqual(value['messages']['en']['source'],'local')
            self.assertTrue(value['messages']['ha']['description'].startswith(CATALOGUE['copy']['ha']['cause']))
        client.converse.assert_called_once()
        kwargs = client.converse.call_args.kwargs
        self.assertEqual(kwargs['modelId'],'test-ha')
        self.assertIn('Hausa',str(kwargs))
        for hidden in ['photo-secret','FictionalIngredient','TEST-123']:
            self.assertNotIn(hidden,str(kwargs))

    def test_bedrock_cannot_add_treatment_or_remove_caution(self):
        client = Mock()
        client.converse.side_effect = [response(['symptom','cause','spray 3ml']),
            response(['symptom','cause']), response({'dose':'bad'}),TimeoutError(),
            dict(response(['cause','symptom','caution']),stopReason='max_tokens')]
        service = Guidance(env=BEDROCK,client=client)
        fallback = Guidance(env={}).for_result(assessment(CODE,None),'en')
        for _ in range(5):
            self.assertEqual(service.for_result(assessment(CODE,None),'en'),fallback)
        self.assertEqual(client.converse.call_count,5)

    def test_missing_model(self):
        with self.assertRaises(ValueError):
            Guidance(env=dict(AGRILENS_EXPLAIN='bedrock'))

    def test_nova_fenced_json_keeps_english_detail(self):
        client = Mock()
        result = response(['symptom','cause','detail','caution'])
        block = result['output']['message']['content'][0]
        block['text'] = '```json\n' + block['text'] + '\n```'
        client.converse.return_value = result
        value = Guidance(env=BEDROCK,client=client).for_result(assessment(),'en')['messages']['en']
        self.assertEqual(value['source'], 'bedrock_composed')
        self.assertIn(CATALOGUE['diseases'][CODE]['detail_en'], value['description'])
