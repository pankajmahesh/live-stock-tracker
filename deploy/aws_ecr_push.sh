#!/bin/bash
# Build the backend and frontend images and push both to Amazon ECR.
# Run from the project root:
#   AWS_REGION=ap-south-1 ./deploy/aws_ecr_push.sh
# Requires: aws CLI logged in (aws login or a profile), Docker running.
set -euo pipefail

: "${AWS_REGION:?set AWS_REGION, e.g. ap-south-1}"
TAG="${IMAGE_TAG:-$(date +%Y%m%d-%H%M%S)}"

ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
REGISTRY="${ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"

aws ecr get-login-password --region "$AWS_REGION" | docker login --username AWS --password-stdin "$REGISTRY"

# push_image <ecr repo name> <Dockerfile>
push_image() {
  local repo="$1" dockerfile="$2"
  local image="${REGISTRY}/${repo}:${TAG}"

  aws ecr describe-repositories --region "$AWS_REGION" --repository-names "$repo" >/dev/null 2>&1 \
    || aws ecr create-repository --region "$AWS_REGION" --repository-name "$repo" \
         --image-scanning-configuration scanOnPush=true >/dev/null

  docker build -t "$image" -f "$dockerfile" .
  docker push "$image"
  echo "Pushed: $image"
}

push_image "${BACKEND_REPO:-portfolio-backend}" Dockerfile
push_image "${WEB_REPO:-portfolio-web}" Dockerfile.web
