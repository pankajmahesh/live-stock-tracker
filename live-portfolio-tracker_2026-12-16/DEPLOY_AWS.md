# Deploy the backend to AWS

Two images:
- **Backend** (`Dockerfile`): `assets/`, `references/` and `requirements.txt`. Python packages are installed during the AWS build.
- **Frontend** (`Dockerfile.web`): Vite app built on AWS with `npm ci` (node_modules are not copied from the Mac), served by nginx, which proxies `/api` to the backend.

Left out of both: `db/`, `tools/`, `data/`, `venv/`, `node_modules/`, `logs/` and `.env`. See the two `.dockerignore` files.

## 1. Build and push the images

```bash
aws login                      # or set up a profile and export AWS_PROFILE
AWS_REGION=ap-south-1 ./deploy/aws_ecr_push.sh
```

The script creates the two ECR repositories (`portfolio-backend`, `portfolio-web`) on first use and prints each pushed image URI.

## 2. Settings the container needs

Pass these as environment variables or from AWS Secrets Manager. Do not put them in the image.

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | Postgres connection string. Or set `PG_HOST`, `PG_PORT`, `PG_USER`, `PG_PASSWORD` instead. |
| `OLLAMA_URL` | Model server URL. Local Ollama is not reachable from AWS, so this needs a host you run. |
| `OLLAMA_API_KEY` | Only if using the Ollama cloud API. |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Optional, for alerts. |

## 3. Run it

Options, simplest first:
- **App Runner** from the ECR image: fewest moving parts, port 8000.
- **ECS on Fargate** behind a load balancer: use this if you need a fixed setup.

Keep the service at **one instance**. The scheduler runs inside the backend process, so multiple copies would run the same jobs twice.

## Not included yet

- **Postgres:** the app reads `localhost:5433` on this machine. Use RDS, or move the data first, and point `DATABASE_URL` at it.
- **Local models:** Gemma and Qwen run on this Mac through Ollama. They won't run in this container.
- **Frontend:** now included as `portfolio-web`. It has not been built yet, because Docker isn't running on this Mac and the local Node (13.7) is too old for Vite 5. The first build on AWS, or a local build after `docker` is started, will confirm it works.
