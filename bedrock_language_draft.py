"""One text-only Bedrock translation draft for offline human review."""
import argparse
import json
import os
from pathlib import Path
from farmer_preview import LANGUAGES, NAMES, HEALTHY, message

CODES = (*NAMES,HEALTHY,'uncertain')


def request(code, lang, env):
    if code not in CODES or lang not in LANGUAGES:
        raise ValueError('Unknown code or language')
    model = env.get('AGRILENS_BEDROCK_MODEL_'+lang.upper()) or env.get('AGRILENS_BEDROCK_MODEL')
    if not model:
        raise ValueError('Configure a Bedrock model ID before requesting a draft')
    prompt = ('Rewrite this fixed message for a maize farmer in '+LANGUAGES[lang]+'. '
              'Use simple wording. Keep uncertainty and the English disease name. '
              'Never add claims, treatments, urgency, severity, chemicals, numbers or diagnoses. '
              'Keep empty descriptions empty. Return just a JSON object with the same keys.\n'
              +json.dumps(message(code,'en'),ensure_ascii=False))
    return dict(modelId=model, messages=[dict(role='user',content=[dict(text=prompt)])],
                inferenceConfig=dict(maxTokens=400,temperature=0))


def draft(client, code, lang, env):
    body = request(code,lang,env)
    result = client.converse(**body)
    blocks = result['output']['message']['content']
    if result.get('stopReason')!='end_turn' or len(blocks)!=1:
        raise ValueError('Incomplete response')
    fields = json.loads(blocks[0]['text'])
    original = message(code,'en')
    if not isinstance(fields,dict) or fields.keys()!=original.keys():
        raise ValueError('Unexpected fields')
    for k,v in fields.items():
        if not isinstance(v,str) or len(v)>800 or bool(v.strip())!=bool(original[k]):
            raise ValueError('Unexpected message contents')
    if code in NAMES and NAMES[code] not in fields['title']:
        raise ValueError('Disease name missing')
    return dict(code=code,language=lang,model_id=body['modelId'],original=original,draft=fields,
                review_required=True,release_approved=False)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('code',choices=CODES)
    parser.add_argument('language',choices=LANGUAGES)
    parser.add_argument('--invoke',action='store_true',help='Send one paid text request. Default is a dry run.')
    args=parser.parse_args()
    if not args.invoke:
        print(json.dumps(request(args.code,args.language,os.environ),indent=2))
    else:
        import boto3
        from botocore.config import Config
        session=boto3.Session(profile_name='agrilens',region_name='eu-west-1')
        client=session.client('bedrock-runtime',config=Config(retries={'total_max_attempts':1},
                              connect_timeout=5,read_timeout=40))
        result=draft(client,args.code,args.language,os.environ)
        from uuid import uuid4
        folder=Path(__file__).resolve().parent/'data/language-review'
        folder.mkdir(exist_ok=True)
        path=folder/f'{args.code}-{args.language}-{uuid4().hex}.json'
        with path.open('x',encoding='utf-8') as f:
            json.dump(result,f,ensure_ascii=False,indent=2)
        print(path)
