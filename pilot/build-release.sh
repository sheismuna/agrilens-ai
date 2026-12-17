#!/usr/bin/env bash
set -euo pipefail

registry=${ECR_URI%%/*}
repository=${ECR_URI#*/}
aws ecr get-login-password | docker login --username AWS --password-stdin "$registry"
model_container=''
test_container=''
cleanup() {
    if [[ -n "$test_container" ]]; then docker stop "$test_container" >/dev/null || true; fi
    if [[ -n "$model_container" ]]; then docker rm "$model_container" >/dev/null || true; fi
    docker logout "$registry" >/dev/null || true
}
trap cleanup EXIT

model_image="$ECR_URI@$MODEL_IMAGE_DIGEST"
docker pull --platform linux/amd64 "$model_image"
model_container=$(docker create "$model_image")
mkdir -p data
docker cp "$model_container:/app/data/." data/
python pilot/preflight.py

tag="git-$GITHUB_SHA-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
candidate="$ECR_URI:$tag"
docker build --platform linux/amd64 -f pilot/Dockerfile -t "$candidate" .
test_container=$(docker run -d --rm --cpus=2 --memory=4g -p 127.0.0.1::8080 \
    -e AGRILENS_ORIGIN=https://app.agrilensai.com "$candidate")
address=$(docker port "$test_container" 8080/tcp)
ready=false
for attempt in {1..30}; do
    if health=$(curl --fail --silent --max-time 3 "http://$address/health") && \
        python -c 'import json,sys; assert json.load(sys.stdin)["ready"] is True' <<<"$health"; then
        ready=true
        break
    fi
    sleep 2
done
if [[ "$ready" != true ]]; then
    docker logs "$test_container" >&2 || true
    echo 'Candidate failed to become ready' >&2
    exit 1
fi
page=$(curl --fail --silent --show-error -H 'Host: app.agrilensai.com' "http://$address/")
grep -q 'AgriLens' <<<"$page"
status=$(curl --silent --show-error -o /dev/null -w '%{http_code}' \
    -H 'Host: app.agrilensai.com' -H 'X-AgriLens: farmer' -H 'Content-Type: image/jpeg' \
    --data-binary 'invalid image' "http://$address/api/check")
[[ "$status" == 400 ]]

docker push "$candidate"
digest=$(aws ecr describe-images --repository-name "$repository" \
    --image-ids "imageTag=$tag" --query 'imageDetails[0].imageDigest' --output text)
[[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]]
echo "uri=$ECR_URI@$digest" >> "$GITHUB_OUTPUT"
