"""Farmer guidance for the Nigeria maize pilot. No live lookup of product status."""
from datetime import datetime, timezone, date
from functools import lru_cache
import json
import logging
import os
from pathlib import Path
import re
from urllib.parse import urlsplit

from farmer_preview import LANGUAGES, NAMES, COPY

LOG = logging.getLogger(__name__)
CATALOGUE = json.loads(Path(__file__).with_name('maize_guidance.json').read_text(encoding='utf8'))


def validate_catalogue(data):
    if (data['version'] != 1 or set(data['diseases']) != set(NAMES)
            or set(data['copy']) != set(LANGUAGES) or not isinstance(data['products'], list)):
        raise ValueError('Invalid maize guidance catalogue')
    for item in data['diseases'].values():
        if item['prevention'] not in ('rotation', 'resistance') or not item['reference'].startswith('https://'):
            raise ValueError('Missing prevention reference')
    for copy in data['copy'].values():
        for key in ('prevention','resistance','rotation','treatment','withheld','label','ingredient','cause','caution'):
            if not isinstance(copy[key], str) or not copy[key].strip():
                raise ValueError('Incomplete farmer guidance')


def label_record(record, code, today):
    """Check reviewed evidence metadata. Only the literal label fields can leave."""
    try:
        if (code not in NAMES or record['country'] != 'NG' or record['crop'] != 'maize'
                or record['disease_code'] != code or record['label_disease_code'] != code
                or record['type'] != 'fungicide' or record['status'] != 'registered'
                or record['agronomist_approved'] is not True or record['release_approved'] is not True
                or not record['reviewer'].strip()):
            return None
        if not (date.fromisoformat(record['reviewed']) <= today
                < min(date.fromisoformat(record['review_until']),date.fromisoformat(record['registration_until']))):
            return None
        reg = urlsplit(record['registration_url'])
        label = urlsplit(record['label_url'])
        if (reg.scheme != 'https' or not reg.hostname
                or not (reg.hostname == 'nafdac.gov.ng' or reg.hostname.endswith('.nafdac.gov.ng'))
                or not reg.path.strip('/') or label.scheme != 'https' or not label.hostname
                or not label.path.strip('/')):
            return None
        name, number, ingredients = record['product'], record['nafdac_number'], record['active_ingredients']
        if (not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 ./%-]{0,89}', name)
                or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9/-]{1,39}', number)
                or not isinstance(ingredients, list) or not 1 <= len(ingredients) <= 6
                or not all(re.fullmatch(r'[A-Za-z][A-Za-z()-]{1,69}', i) for i in ingredients)):
            return None
        return dict(product=name, registration=number, ingredients=ingredients)
    except (TypeError, KeyError, ValueError, AttributeError):
        return None


def bedrock_client():
    import boto3
    from botocore.config import Config
    return boto3.client('bedrock-runtime', config=Config(connect_timeout=2, read_timeout=6,
                        retries={'total_max_attempts': 1}))


class Guidance:
    def __init__(self, catalogue=CATALOGUE, *, env=None, client=None):
        validate_catalogue(catalogue)
        self.data = catalogue
        env = os.environ if env is None else env
        self.labels_enabled = env.get('AGRILENS_NG_LABELS') == 'enabled'
        self.models = {}
        if env.get('AGRILENS_EXPLAIN') == 'bedrock':
            for lang in LANGUAGES:
                self.models[lang] = env.get('AGRILENS_BEDROCK_MODEL_'+lang.upper()) or env.get('AGRILENS_BEDROCK_MODEL')
            if not any(self.models.values()):
                raise ValueError('Bedrock explanations require a model ID')
        self.client = client
        self.explain = lru_cache(maxsize=40)(self._explain)

    def _explain(self, code, lang, agreement):
        # Finite input set. Cache only successful plans, never request or image data.
        words = self.data['copy'][lang]
        clauses = dict(symptom=COPY[lang][code], cause=words['cause'], caution=words['caution'])
        if lang == 'en':
            clauses['detail'] = self.data['diseases'][code]['detail_en']
        context = dict(crop='maize', possible_disease=NAMES[code], language=LANGUAGES[lang],
                       second_assessment='agrees' if agreement else 'inconclusive', clauses=clauses)
        prompt = ('Compose a short explanation for a maize farmer using only the supplied clauses. '
                  'Choose the most useful order. Include symptom, cause and detail when provided. Include caution when '
                  'the second assessment is inconclusive or symptoms could be confusing. '
                  'Never diagnose or prescribe. Return just a JSON array of unique clause keys, '
                  'in reading order.\n' + json.dumps(context, ensure_ascii=False))
        if self.client is None:
            self.client = bedrock_client()
        result = self.client.converse(modelId=self.models[lang],
            messages=[dict(role='user',content=[dict(text=prompt)])],
            inferenceConfig=dict(maxTokens=120,temperature=0))
        blocks = result['output']['message']['content']
        if result.get('stopReason') != 'end_turn' or len(blocks) != 1 or set(blocks[0]) != {'text'}:
            raise ValueError('Incomplete explanation')
        text = blocks[0]['text'].strip()
        fenced = re.fullmatch(r'```(?:json)?\s*([\s\S]*?)\s*```', text, flags=re.IGNORECASE)
        order = json.loads(fenced.group(1) if fenced else text)
        required = {'symptom','cause'} if agreement else set(clauses)
        if 'detail' in clauses:
            required.add('detail')
        if (not isinstance(order,list) or not 2 <= len(order) <= len(clauses) or len(order) != len(set(order))
                or not required <= set(order) <= set(clauses)):
            raise ValueError('Invalid clause selection')
        return ' '.join(clauses[k] for k in order)

    def for_result(self, assessment, language, *, today=None):
        code = assessment['farmer']['disease_code']
        if code not in NAMES:
            return None
        results = assessment['results']
        agreement = len(results) == 2 and all(
            r.get('status') == 'likely' and r.get('disease_code') == code for r in results)
        entry = self.data['diseases'][code]
        label = None
        if self.labels_enabled and agreement:
            today = today or datetime.now(timezone.utc).date()
            matches = [x for r in self.data['products'] if (x := label_record(r, code, today))]
            if len(matches) == 1:
                label = matches[0]
        messages = {}
        for lang, words in self.data['copy'].items():
            description = COPY[lang][code] + ' ' + words['cause']
            if lang == 'en':
                description += ' ' + entry['detail_en']
            if not agreement:
                description += ' ' + words['caution']
            messages[lang] = dict(description=description, prevention_title=words['prevention'],
                prevention=words[entry['prevention']], treatment_title=words['treatment'],
                treatment=words['label' if label else 'withheld'], ingredient_title=words['ingredient'],
                source='local')
        if self.models.get(language):
            try:
                messages[language].update(description=self.explain(code, language, agreement),
                                          source='bedrock_composed')
            except Exception as exc:
                LOG.warning('Using local farmer explanation (%s)', type(exc).__name__)
        return dict(country='NG', messages=messages, label=label,
                    status='label_reference' if label else 'review_required')
