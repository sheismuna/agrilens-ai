"""Offline, pinned safetensors evaluation. No training or application integration."""
from collections import Counter,defaultdict
from contextlib import closing
import argparse,hashlib,io,json,math,sqlite3,time,os
from importlib.metadata import version
from pathlib import Path
from image_validation import prepare_image

REPOS={'convnext':'ixrbhii/maize-disease-convnext','resnet50':'mesabo/agri-plant-disease-resnet50'}
CANONICAL={
 'Common Rust':'Corn_Common_Rust','Gray Leaf Spot':'Corn_Gray_Leaf_Spot',
 'Northern Leaf Blight':'Corn_Northern_Leaf_Blight','Healthy':'Corn_Healthy',
 'Corn_(maize)___Cercospora_leaf_spot Gray_leaf_spot':'Corn_Gray_Leaf_Spot',
 'Corn_(maize)___Common_rust_':'Corn_Common_Rust',
 'Corn_(maize)___Northern_Leaf_Blight':'Corn_Northern_Leaf_Blight','Corn_(maize)___healthy':'Corn_Healthy'}
POLICY={'minimum_top_score':.70,'minimum_margin':.15,'calibrated':False,'scope':'four-maize-classes-only-v1'}


def load(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def digest(value):return hashlib.sha256(json.dumps({k:v for k,v in value.items() if k!='job_sha256'},sort_keys=True,allow_nan=False).encode()).hexdigest()
def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def freeze(path,value):
    if path.exists():
        if load(path)!=value:raise ValueError('Frozen evaluation/configuration changed')
    else:
        with path.open('x',encoding='utf-8') as f:json.dump(value,f,indent=2,allow_nan=False);f.write('\n')


def assess(labels,scores, *, canonical=None):
    if len(labels)!=len(scores) or len(labels)<2 or len(set(labels))!=len(labels):raise ValueError('Invalid label/output dimensions')
    if any(type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=1 for x in scores):raise ValueError('Invalid native scores')
    if not math.isclose(sum(scores),1,abs_tol=1e-4):raise ValueError('Native scores not normalized')
    order=sorted(range(len(scores)),key=lambda i:scores[i],reverse=True)
    mapping = CANONICAL if canonical is None else canonical
    top=order[0];margin=scores[top]-scores[order[1]];code=mapping.get(labels[top])
    reason='unsupported_top_label' if code is None else 'low_native_score' if scores[top]<.70 else 'close_native_scores' if margin+1e-9<.15 else 'uncalibrated_score_rule'
    accepted=reason=='uncalibrated_score_rule'
    return {'status':'likely' if accepted else 'uncertain','disease_code':code if accepted else None,'reason':reason,
            'native_top_label':labels[top],'native_top_canonical':code,'native_top_score':scores[top],'native_margin':margin,
            'native_predictions':[{'label':labels[i],'score':scores[i]} for i in order],
            'confidence':None,'confidence_is_calibrated':False,'guidance':None,'release_approved':False}


def specification(name,directory):
    if name not in REPOS:raise ValueError('Unknown pretrained candidate')
    manifest=load(directory/'manifest.json');cfg=load(directory/'config.json')
    if manifest['repository']!=REPOS[name]:raise ValueError('Candidate repository mismatch')
    if sha(directory/'model.safetensors')!=manifest['weight_sha256'] or (directory/'model.safetensors').stat().st_size!=manifest['weight_bytes']:raise ValueError('Weights checksum/size mismatch')
    for f in manifest['files']:
        path=(directory/f['path']).resolve()
        if not path.is_relative_to(directory.resolve()) or sha(path)!=f['sha256']:raise ValueError('Pinned metadata changed')
    if name=='convnext':
        if cfg.get('architecture')!='convnext_small' or cfg.get('num_classes')!=11:raise ValueError('Unexpected ConvNeXt architecture')
        labels=cfg['label_names'];recipe={'implementation':'timm.data.create_transform','is_training':False,
            'input_size':cfg['pretrained_cfg']['input_size'],'interpolation':cfg['pretrained_cfg']['interpolation'],
            'crop_pct':cfg['pretrained_cfg']['crop_pct'],'mean':cfg['pretrained_cfg']['mean'],'std':cfg['pretrained_cfg']['std']}
    else:
        if cfg.get('architectures')!=['ResNetForImageClassification'] or cfg.get('model_type')!='resnet' or cfg.get('auto_map'):raise ValueError('Unexpected ResNet architecture')
        labels=[cfg['id2label'][str(i)] for i in range(len(cfg['id2label']))]
        if len(labels)!=38 or any(cfg['label2id'].get(label)!=i for i,label in enumerate(labels)):raise ValueError('Invalid ResNet label indices')
        recipe={'implementation':'transformers.ConvNextImageProcessor','configuration':load(directory/'preprocessor_config.json')}
    if len(set(labels))!=len(labels) or set(CANONICAL.values())!={CANONICAL.get(l) for l in labels if l in CANONICAL}:raise ValueError('Missing canonical comparison classes')
    spec={'candidate':name,'repository':manifest['repository'],'revision':manifest['revision'],'weight_sha256':manifest['weight_sha256'],
          'metadata_files':manifest['files'],'licence_tag':manifest['licence_tag'],'labels':labels,'preprocessing':recipe,
          'gateway_recipe':'prepare_image-exif-rgb-jpeg90-v1','policy':POLICY,
          'packages':{k:version(k) for k in ('torch','torchvision','timm','transformers','safetensors','Pillow')},
          'device':'cpu','inference_threads':4,'schema':'local-pretrained-evaluation-v1'}
    return spec,cfg


class LocalModel:
    def __init__(self,name,directory):
        os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
        self.spec,cfg=specification(name,directory)
        import torch
        from safetensors.torch import load_file
        torch.set_num_threads(4)
        self.torch=torch
        if name=='convnext':
            import timm
            self.model=timm.create_model('convnext_small',pretrained=False,num_classes=11)
            self.processor=timm.data.create_transform(**{k:v for k,v in self.spec['preprocessing'].items() if k!='implementation'})
        else:
            from transformers import ResNetConfig,ResNetForImageClassification,ConvNextImageProcessor
            self.model=ResNetForImageClassification(ResNetConfig(**cfg))
            self.processor=ConvNextImageProcessor.from_dict(self.spec['preprocessing']['configuration'])
        state=load_file(str(directory/'model.safetensors'),device='cpu')
        result=self.model.load_state_dict(state,strict=True)
        if result.missing_keys or result.unexpected_keys:raise ValueError('Weights do not match architecture')
        del state
        self.model=self.model.float().cpu().eval()

    def predict(self,contents,content_type):
        from PIL import Image
        normalized=prepare_image(contents,content_type)
        with Image.open(io.BytesIO(normalized)) as im:
            rgb=im.convert('RGB')
            pixels=self.processor(rgb).unsqueeze(0) if self.spec['candidate']=='convnext' else self.processor(images=rgb,return_tensors='pt')['pixel_values']
        with self.torch.inference_mode():
            result=self.model(pixels.float().cpu());logits=result if self.spec['candidate']=='convnext' else result.logits
            if tuple(logits.shape)!=(1,len(self.spec['labels'])):raise ValueError('Output width differs from published labels')
            scores=logits.softmax(-1)[0].tolist()
        return assess(self.spec['labels'],scores)


class PredictionCache:
    def __init__(self,path,spec,predictor):self.path,self.spec,self.predictor=path,spec,predictor
    def predict(self,data,content_type):
        prepare_image(data,content_type);key=hashlib.sha256(data).hexdigest();identity=json.dumps(self.spec,sort_keys=True,allow_nan=False)
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript('CREATE TABLE IF NOT EXISTS metadata (id INTEGER PRIMARY KEY, identity TEXT); CREATE TABLE IF NOT EXISTS attempts(hash TEXT PRIMARY KEY,status TEXT,payload TEXT);')
            db.execute('BEGIN IMMEDIATE');previous=db.execute('select identity from metadata where id=1').fetchone()
            if previous and previous[0]!=identity:raise ValueError('Local model cache identity changed')
            db.execute('insert or ignore into metadata values(1,?)',(identity,))
            old=db.execute('select status,payload from attempts where hash=?',(key,)).fetchone()
            if old:
                db.commit()
                if old[0]!='success':raise ValueError('Prior failed/incomplete local attempt retained')
                return {**json.loads(old[1]),'cached':True}
            db.execute("insert into attempts values(?,'started',NULL)",(key,));db.commit();started=time.monotonic()
            try:
                result=self.predictor(data,content_type);result={**result,'prediction_seconds':round(time.monotonic()-started,6)}
                payload=json.dumps(result,allow_nan=False)
                db.execute("update attempts set status='success',payload=? where hash=?",(payload,key));db.commit()
            except Exception as exc:
                db.execute("update attempts set status='failed',payload=? where hash=?",(json.dumps({'error_type':type(exc).__name__}),key));db.commit()
                raise RuntimeError('Local inference failed; attempt retained') from None
            return {**result,'cached':False}


def cases(root):
    library=root/'data/plantvillage/9e97599868962bd0079b8db4b7f1efa9185fa1e7'
    disease=load(root/'data/decision-audit-v1/job.json');controls=load(root/'data/screening-v1/job.json');field=load(root/'data/cds-field-v1/field-job.json')
    if disease['job_sha256']!=digest(disease) or controls['job_sha256']!=digest(controls):raise ValueError('Frozen source job changed')
    rows=[]
    for r in disease['images']:rows.append({'set':'disease_development','id':r['archive_member'],'path':str(library/r['local_path']),'sha256':r['image_sha256'],'expected':r['target_disease_code']})
    for r in controls['images']:rows.append({'set':'crop_quality_controls','id':r['image_id'],'path':str(root/r['local_path']),'sha256':r['image_sha256'],'expected':None,'stratum':r['stratum'],'group_id':r['group_id']})
    for r in field['images']:rows.append({'set':'observed_field_development','id':r['image_id'],'path':str(root/'data/cds-field-v1'/(r['image_id']+'.jpg')),'sha256':r['image_sha256'],'expected':r['disease_code'],'stratum':r['source_class']})
    if len(rows)!=69:raise ValueError('Expected frozen 15 disease + 24 controls + 30 field cases')
    for r in rows:
        p=Path(r['path']).resolve()
        if not p.is_relative_to(root) or sha(p)!=r['sha256']:raise ValueError('Image source changed or escapes root')
    return rows,{'disease_job':disease['job_sha256'],'screening_job':controls['job_sha256'],'field_job':digest(field)}


def summary(rows):
    groups=defaultdict(Counter)
    for c in rows:
        group=groups[c['set']];group['total']+=1
        if 'error' in c:group['errors']+=1;continue
        p=c['prediction'];accepted=p['status']=='likely'
        group['accepted' if accepted else 'uncertain']+=1
        if c['set']=='crop_quality_controls':
            group[c['stratum']+'_total']+=1;group[c['stratum']+'_accepted']+=int(accepted)
        elif c['expected'] is not None:
            group['known_total']+=1;group['native_top_correct']+=int(p['native_top_canonical']==c['expected'])
            group['accepted_correct']+=int(accepted and p['disease_code']==c['expected'])
            group['accepted_wrong']+=int(accepted and p['disease_code']!=c['expected'])
            group['known_uncertain']+=int(not accepted)
        else:
            group['unsupported_total']+=1;group['unsupported_false_accept']+=int(accepted)
    return {k:dict(v) for k,v in groups.items()}


def run(root,name):
    rows,sources=cases(root);output=root/'data/pretrained-evaluation-v1'/name;output.mkdir(parents=True,exist_ok=True)
    if (output/'report.json').exists():raise ValueError('Evaluation report already retained')
    model=LocalModel(name,root/'data/pretrained-models'/name)
    config={'identity':model.spec,'source_jobs':sources,'stage':'observed public development comparison; not final field accuracy',
            'criteria':{'disease':'more than 6 correct accepted known; <=1 wrong; zero unsupported false accepts/errors; correct GLS and NLB',
                        'controls':'no other-plant/object/poor-quality accepted; >=7/8 maize accepted; no errors',
                        'field':'at least 16/20 correct accepted known; <=1 wrong; zero unsupported false accepts/errors'}}
    freeze(output/'config.json',config);cache=PredictionCache(str(output/'ledger.sqlite3'),model.spec,model.predict);results=[]
    for row in rows:
        case={k:v for k,v in row.items() if k!='path'}
        try:case['prediction']=cache.predict(Path(row['path']).read_bytes(),'image/jpeg')
        except Exception as exc:case['error']=type(exc).__name__
        results.append(case)
        print(name,'cases:',len(results),'errors:',sum('error' in c for c in results),flush=True)
        if 'error' in case:break
    metrics=summary(results);d=metrics.get('disease_development',{});q=metrics.get('crop_quality_controls',{});f=metrics.get('observed_field_development',{})
    coverage=all(any(c['set']=='disease_development' and c['expected']==code and c.get('prediction',{}).get('disease_code')==code for c in results) for code in ('Corn_Gray_Leaf_Spot','Corn_Northern_Leaf_Blight'))
    checks={'disease_candidate':d.get('total')==15 and d.get('accepted_correct',0)>6 and d.get('accepted_wrong',0)<=1 and d.get('unsupported_false_accept',0)==0 and d.get('errors',0)==0 and coverage,
            'controls_candidate':q.get('total')==24 and q.get('usable_maize_accepted',0)>=7 and all(q.get(k+'_accepted',0)==0 for k in ('other_plant','non_plant','synthetic_quality')) and q.get('errors',0)==0,
            'field_candidate':f.get('total')==30 and f.get('accepted_correct',0)>=16 and f.get('accepted_wrong',0)<=1 and f.get('unsupported_false_accept',0)==0 and f.get('errors',0)==0}
    report={'configuration':config,'cases':results,'metrics':metrics,'checks':checks,'complete':len(results)==69,
            'combined_experimental_candidate':all(checks.values()),'release_approved':False,'aws_inference_calls':0,
            'limitations':['Source-labelled public development images; training overlap and physical plant independence unverified.',
                           'Publisher accuracy is not independent field evidence; no threshold tuning performed.',
                           'Unsupported top labels are withheld in four-class scope; not proof of recognising unknown plants/objects.',
                           'Native scores are uncalibrated and never probabilities of disease correctness.',
                           'Synthetic quality cases share parents; cached repeats are not independent observations.',
                           'Local CPU execution; no custom training, advice or live integration.']}
    freeze(output/'report.json',report);return {k:report[k] for k in ('metrics','checks','complete','combined_experimental_candidate')}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--candidate',choices=tuple(REPOS),required=True);parser.add_argument('--run',action='store_true');a=parser.parse_args()
    if not a.run:parser.error('--run required for local model execution')
    print(json.dumps(run(Path.cwd(),a.candidate),indent=2))
