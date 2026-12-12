# Cloud deployment

How TimeWise runs in the cloud for the capstone demo, at $0. This follows
Option A in DEPLOYMENT_PLAN.md (Dec 4, 2026 draft).

Everything for deployment lives in this folder, apart from the workflow file
`.github/workflows/deploy.yml`, which GitHub only reads from that folder.

```
deployment/
  README.md        this guide
  render.yaml      settings record for the Render API service
  terraform/
    bootstrap/     state bucket, budgets, GitHub deploy role (run once by a person)
    live/          S3 + CloudFront (applied by the Deploy workflow)
```

## The shape

```
browser
  └─ https://<id>.cloudfront.net        AWS CloudFront (Terraform, terraform/live)
       ├─ /*      → private S3 bucket   React build (frontend/dist), via Origin Access Control
       └─ /api/*  → Render free web     FastAPI (render.yaml)
                       └─ Neon free     PostgreSQL 18, project "timewise", aws-us-east-2
Auth0 issues the tokens; the API checks them (TIMEWISE_AUTH_MODE=oidc).
```

One origin for the whole app, so the frontend keeps its relative `/api/v1/...`
calls and the backend needs no CORS.

### Why not App Runner (the original proposal)

AWS closed App Runner to new customers on April 30, 2026, so a new account can't
use it. The AWS replacements (ECS Fargate, ECS Express Mode) need an Application
Load Balancer, which bills every hour even when nobody visits, and Fargate
itself bills per hour. That would use up the $100 credit in roughly two months
and leaves nothing for the demo period. So the container moves to Render's free
web service, AWS keeps the parts that are free forever (S3 and CloudFront), and
the database moves from RDS to Neon's free plan. The cost is cold starts: see
below.

## Branches and deploys

Feature branch → PR into `develop` (CI) → auto-promoted PR `develop` → `main` (CI)
→ push to `main` (CI) → deploy.

Only `main` deploys. Both halves deploy the same commit, and only after the
**CI** workflow passes on that push:

- **Backend:** the Deploy workflow starts a Render deploy through the service's
  deploy hook, right after CI passes on `main`.
- **Frontend:** `.github/workflows/deploy.yml` starts when CI completes on `main`,
  runs `terraform apply` for `terraform/live`, builds the frontend, uploads it,
  then checks that the page and `/api/v1/health` answer. Any failure turns the
  run red and GitHub emails whoever pushed.

`develop` never deploys, so a broken develop can't take the demo down.

## What lives where

| Piece | Managed by | Why |
|---|---|---|
| S3 + CloudFront + Origin Access Control + SPA rewrite | Terraform, `terraform/live` | Applied by the Deploy workflow |
| State bucket, two budgets, GitHub OIDC deploy role | Terraform, `terraform/bootstrap` | Run once by a person |
| Render web service | Render dashboard, settings recorded in `render.yaml` | Render's Terraform provider only accepts paid plans |
| Neon database | Neon console | Neon's Terraform provider is still in beta |
| Auth0 tenant | Auth0 dashboard | Needs the CloudFront URL in three lists |

Secrets (the database URL and the recovery signing key) live only in Render's
environment settings.
Everything in GitHub repository variables is public-safe (Auth0 domain,
client ID and audience end up in the browser bundle anyway).

## One-time setup

1. **Neon:** project `timewise` (aws-us-east-2), database `timewise`, owner role
   `timewise_app`. Already migrated to head and seeded with the 43 learning resources.
2. **Render:** the service `timewise-api` exists (free plan, Ohio, branch `main`,
   https://timewise-api-y3mq.onrender.com). Its settings are in `render.yaml`.
   Two secrets are typed in by hand under Render → timewise-api → Environment:
   - `TIMEWISE_DATABASE_URL`: Neon → Connect → **direct** (pooled off) connection
     string, with `postgresql://` changed to `postgresql+psycopg://`.
   - `TIMEWISE_RECOVERY_SIGNING_KEY_HEX`: output of
     `python -c "import secrets; print(secrets.token_hex(32))"`.
3. **AWS bootstrap:** the state bucket, both budgets and the deploy role
   `timewise-github-deploy` already exist (created Dec 11, 2026). `terraform/bootstrap`
   describes them and adopts them with import blocks the first time someone runs it.
4. **GitHub repository secrets** (Settings → Secrets and variables → Actions → Secrets):
   - `PROMOTE_TOKEN`: a fine-grained personal access token for this repository
     only, with Contents, Pull requests and Workflows set to read and write. The
     promote workflow uses it, because GitHub doesn't start CI or Deploy from
     merges made with the built-in token.
   - `RENDER_DEPLOY_HOOK_URL`: Render → timewise-api → Settings → Deploy Hook.
5. **GitHub repository variables** (Settings → Secrets and variables → Actions → Variables):
   `AWS_DEPLOY_ROLE_ARN`, `AWS_STATE_BUCKET`, `RENDER_API_HOST`,
   `VITE_AUTH0_DOMAIN`, `VITE_AUTH0_CLIENT_ID`, `VITE_AUTH0_AUDIENCE`.
6. **First deploy:** Actions → Deploy → Run workflow on `main`. The job summary
   shows the site URL.
7. **Auth0** (SPA application settings), with `<site>` = that URL:
   - Allowed Callback URLs: `<site>/auth/callback`
   - Allowed Logout URLs: `<site>`
   - Allowed Web Origins: `<site>`

## Running Terraform by hand

```bash
cd deployment/terraform/live
cp backend.hcl.example backend.hcl            # gitignored
cp terraform.tfvars.example terraform.tfvars  # gitignored; Render host name
terraform init -backend-config=backend.hcl
terraform plan
```

## Cost

| Service | Plan | Limit that matters |
|---|---|---|
| CloudFront | Always free | 1 TB out, 10M requests a month |
| S3 | Free plan credits | A few MB of build files |
| Render web | Free | 750 instance hours a month, sleeps after 15 min idle |
| Neon | Free | 0.5 GB storage, 100 compute hours a month |
| Budgets | First two free | `timewise-zero-spend` ($0.01 after credits), `timewise-gross-usage` ($5 before credits) |

The AWS account is on the Free plan, so AWS can't charge a card while it stays
on that plan. Never upgrade it to Paid, and never add NAT gateways, load
balancers, Elastic IPs, VPC endpoints, KMS keys or RDS.

## Things to know

- **Cold starts:** Render free sleeps after 15 minutes idle and takes about a
  minute to wake. CloudFront waits at most 60 seconds, so the first request
  after a nap can fail with a 504. Before a demo, open
  `https://<service>.onrender.com/api/v1/health` directly and wait for `ok`.
- **Migrations** run at Render start (`alembic upgrade head`), because free
  instances have no pre-deploy step. A migration that fails stops the deploy and
  Render keeps the previous version running.
- **Sign-ups:** `TIMEWISE_SELF_REGISTRATION=enabled` lets any Auth0 user create
  a TimeWise account. Set it to `disabled` in Render after the demo.
- **Teardown** (before the Free plan account closes in June 2027):
  `terraform destroy` in `terraform/live`, then remove the rest of
  `terraform/bootstrap` by hand (the state bucket has `prevent_destroy`).
