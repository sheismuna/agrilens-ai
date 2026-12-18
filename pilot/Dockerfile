FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HOME=/tmp
COPY requirements-pretrained-eval.txt ./
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.15.0+cpu torchvision==0.29.2+cpu && \
    pip install --no-cache-dir -r requirements-pretrained-eval.txt gunicorn==23.0.0 && pip check
COPY requirements-bedrock.txt ./
RUN pip install --no-cache-dir -r requirements-bedrock.txt && pip check
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*
COPY treatment.py ./treatment.py
COPY maize_guidance.json ./maize_guidance.json
COPY farmer_server.py ./farmer_server.py
COPY farmer_accounts.py ./farmer_accounts.py
COPY leaf_engine.py ./leaf_engine.py
COPY farmer_preview.py ./farmer_preview.py
COPY pretrained_evaluation.py ./pretrained_evaluation.py
COPY image_validation.py ./image_validation.py
COPY hausa_voice.py ./hausa_voice.py
COPY farmer_web/index.html ./farmer_web/index.html
COPY farmer_web/style.css ./farmer_web/style.css
COPY farmer_web/app.js ./farmer_web/app.js
COPY farmer_web/field.svg ./farmer_web/field.svg
COPY data/pretrained-models/convnext/manifest.json ./data/pretrained-models/convnext/manifest.json
COPY data/pretrained-models/convnext/config.json ./data/pretrained-models/convnext/config.json
COPY data/pretrained-models/convnext/README.md ./data/pretrained-models/convnext/README.md
COPY data/pretrained-models/convnext/model.safetensors ./data/pretrained-models/convnext/model.safetensors
COPY data/maize-round5-v1/cache.json ./data/maize-round5-v1/cache.json
COPY data/maize-round5-v1/candidate/config.json ./data/maize-round5-v1/candidate/config.json
COPY data/maize-round5-v1/candidate/maize-head.safetensors ./data/maize-round5-v1/candidate/maize-head.safetensors
COPY data/maize-round6-v1/cache.json ./data/maize-round6-v1/cache.json
COPY data/maize-round6-v1/candidate/config.json ./data/maize-round6-v1/candidate/config.json
COPY data/maize-round6-v1/candidate/maize-head.safetensors ./data/maize-round6-v1/candidate/maize-head.safetensors
USER 10001:10001
RUN python -c "from farmer_server import Comparison, Guidance; Guidance(); Comparison()"
EXPOSE 8080
CMD ["gunicorn","--bind","0.0.0.0:8080","--workers","1","--threads","4","--timeout","120","--worker-tmp-dir","/tmp","farmer_server:pilot()"]
