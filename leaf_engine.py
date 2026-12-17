"""Shared offline AgriLens model runner, independent of training and HTTP."""
import io
from pathlib import Path
import threading
import time

from PIL import Image
from farmer_preview import preview
from image_validation import prepare_image, InvalidImage
from pretrained_evaluation import LocalModel, POLICY, CANONICAL, assess, load, sha

DATA = Path(__file__).resolve().parent/'data'
CLASSES = ['Healthy','Common Rust','Gray Leaf Spot','Northern Leaf Blight','Northern Leaf Spot','Unsupported']
MAP = {**CANONICAL,'Northern Leaf Spot':'Corn_Northern_Leaf_Spot'}


def compare_status(results):
    a,b = results
    if a['status']=='uncertain' and b['status']=='uncertain':
        return 'Both uncertain'
    if a['status']=='uncertain' or b['status']=='uncertain':
        return 'One model is uncertain'
    return 'Models agree' if a['disease_code']==b['disease_code'] else 'Models disagree'


class Comparison:
    def __init__(self):
        from safetensors.torch import load_file
        self.local = LocalModel('convnext',DATA/'pretrained-models/convnext')
        self.heads = []
        self.lock = threading.Lock()
        for n in (5,6):
            folder = DATA/f'maize-round{n}-v1'
            cfg = load(folder/'candidate/config.json')
            weights = folder/'candidate/maize-head.safetensors'
            if (sha(weights)!=cfg['weights_sha256'] or cfg['labels']!=CLASSES or
                    sha(folder/'cache.json')!=cfg['cache_sha256'] or
                    load(folder/'cache.json')['model']!=self.local.spec or
                    any(cfg['policy'][k]!=POLICY[k] for k in ('minimum_top_score','minimum_margin','calibrated'))):
                raise ValueError(f'Round {n} files or policy do not match')
            head = self.local.torch.nn.Linear(768,len(CLASSES))
            head.load_state_dict(load_file(str(weights)),strict=True)
            self.heads.append(head.eval())

    def compare(self, data, mime):
        with self.lock, self.local.torch.inference_mode():
            start = time.perf_counter()
            clean = prepare_image(data,mime)
            with Image.open(io.BytesIO(clean)) as img:
                w,h = img.size
                if max(w,h)>8*min(w,h):
                    raise InvalidImage('Use a less elongated crop of the leaf.')
                pixels = self.local.processor(img.convert('RGB')).unsqueeze(0)
            net = self.local.model
            vector = net.forward_head(net.forward_features(pixels),pre_logits=True)
            # Both rounds use the same verified six-label order and thresholds.
            results = [dict(assess(CLASSES,head(vector).softmax(-1)[0].tolist(),canonical=MAP),round=i)
                       for i,head in enumerate(self.heads,5)]
            return dict(results=results,comparison=compare_status(results),farmer=preview(results),
                        duration_ms=round((time.perf_counter()-start)*1000),experimental=True,
                        release_approved=False)
