# Infrastructure

Terraform-only deployment (PRD 12): `terraform apply` builds/pushes images, provisions
every AWS resource, seeds the dummy dataset, and installs the Helm release in one command;
`terraform destroy` tears it all down in reverse.

**Status: multiple real `terraform apply` attempts against a live AWS account on
2026-07-19.** `terraform plan` was clean (60 resources, 0 errors) from the start, but
`apply` itself hit six real, account/API/environment-specific errors across several
retries -- all fixed now, see "Bugs found on the first real apply" below, but a fully
clean end-to-end `apply` hasn't been confirmed yet. No AWS credit ceiling has been set
(see the root README's "Status" section) -- destroy promptly after each demo session.

## Layout

```
infra/
├── modules/
│   ├── network/        VPC, multi-AZ public/private subnets, one NAT gateway per AZ
│   ├── eks/             EKS Auto Mode cluster + OIDC provider for IRSA
│   ├── iam/              IRSA role for the app pod (Secrets Manager read, X-Ray/AMP write)
│   ├── database/         Aurora PostgreSQL Serverless v2 + pgvector + read-only SQL Agent role
│   ├── cache/            ElastiCache Serverless for Redis
│   ├── security/         Secrets Manager secret + regional WAFv2 web ACL
│   ├── images/           Builds + pushes backend/frontend images to ECR (docker/aws CLIs via local-exec)
│   ├── app/              k8s Secret/ServiceAccount + Helm release
│   ├── seed/             Kubernetes Job that runs data.seed.seed_runner after database applies
│   ├── observability/    Amazon Managed Prometheus + Amazon Managed Grafana
│   └── edge/             CloudFront (+ optional ACM/Route 53) in front of the ALB
└── envs/dev/            Root module wiring every module together for one environment
```

## Deploying

```bash
cd infra/envs/dev
cp terraform.tfvars.example terraform.tfvars   # fill in API keys
terraform init
terraform apply
```

## Bugs found on the first real apply (2026-07-19), now fixed

`terraform plan` validated cleanly (60 resources, 0 errors) since it never actually calls
the AWS/Docker APIs that rejected these -- only a real `apply` surfaces them:

- **`InvalidParameterCombination: Cannot find version 15.8 for aurora-postgresql`** --
  `infra/modules/database/main.tf` hardcoded `engine_version = "15.8"` on the
  `aws_rds_cluster`. Available Aurora PostgreSQL versions vary by account/region and
  change over time; a pinned version can simply not exist for a given account. Fixed by
  omitting `engine_version` entirely (on both the cluster and
  `aws_rds_cluster_instance.writer`) so AWS picks that account/region's current default.
- **`InvalidParameterException: When EKS Auto Mode is enabled, bootstrapSelfManagedAddons
  must be set to false`** -- `aws_eks_cluster.this` (in `infra/modules/eks/main.tf`) never
  set `bootstrap_self_managed_addons`, which defaults to `true` in the provider but is
  incompatible with `compute_config.enabled = true` (Auto Mode). Fixed by explicitly
  setting `bootstrap_self_managed_addons = false`.
- **`Error running legacy build: failed to read dockerfile: archive/tar: invalid tar
  header`** -- the backend image's Docker build context (`infra/modules/images/main.tf`,
  `var.repo_root`) was the entire repo root, which includes
  `infra/envs/dev/.terraform/providers/**` -- Terraform's own provider plugin binaries,
  deeply nested and large enough to break the `kreuzwerker/docker` provider's tar
  packaging outright. Fixed by adding a root-level `.dockerignore` excluding
  `.terraform/`, `.git/`, `__pycache__/`, `.deepeval/`, `venv/`, and `.env` (the last one
  because a real secret has no business being copyable into an image layer regardless of
  the tar bug).
- **`ValidationException: SSO is not enabled in any region`** -- `aws_grafana_workspace`
  (in `infra/modules/observability/main.tf`) hardcoded `authentication_providers =
  ["AWS_SSO"]`, which requires AWS IAM Identity Center enabled account-wide -- an
  account-level prerequisite most personal/non-Organizations AWS accounts don't have, and
  setting it up is well outside the scope of standing up a demo. Fixed by making the
  entire Grafana workspace (+ its IAM role/policy) conditional on a new
  `var.enable_grafana` (default `false`); Amazon Managed Prometheus is unaffected and
  still created either way, since it doesn't require SSO. Set `enable_grafana = true` in
  `terraform.tfvars` if your account already has Identity Center enabled.
- **`dial tcp 10.42.x.x:5432: i/o timeout` on `postgresql_role.sql_agent_readonly` /
  `postgresql_extension.pgvector`** -- these two resources used to run via a `postgresql`
  Terraform provider connecting directly from whatever machine runs `terraform apply` to
  Aurora's endpoint. That endpoint resolves to a private VPC IP, and the database security
  group only allows connections from inside the VPC -- a local `terraform apply` can never
  reach it, no matter how long you wait or retry (not transient, not a VPN/network-speed
  issue, not fixed by `depends_on` ordering -- all tried, in that order, before finding the
  real cause). Fixed by removing the `postgresql` provider from `infra/modules/database`
  entirely: the role is now created by `data/seed/seed_runner.py` (`_ensure_readonly_role`,
  idempotent `CREATE ROLE IF NOT EXISTS`), which runs as a Kubernetes Job pod *inside* the
  cluster's private subnets via `infra/modules/seed` -- the one place in this whole stack
  that can actually open a connection to Aurora. The `database` module still generates the
  role's random password (`random_password.readonly_role`, a local computation needing no
  network) and passes it through the app's Kubernetes Secret, same as before.
- **`unable to list Docker images: context deadline exceeded` (recurred 3x, unrelated to
  what else changed) / `unpigz: corrupted -- invalid deflate data` / `archive/tar: invalid
  tar header`** -- `infra/modules/images` originally used the `kreuzwerker/docker`
  Terraform provider's `docker_image`/`docker_registry_image` resources to build and push.
  That provider's own API client proved unreliable against a real Windows/Docker Desktop
  setup under this project's heavy dependency stack (PyTorch, the LangChain ecosystem,
  crewai's transitive tree) -- three different, seemingly-unrelated failure modes across
  repeated attempts, while a plain `docker build`/`docker push` in the same environment
  worked fine every time it was tried directly. Fixed by replacing those resources with
  `null_resource` + `local-exec` provisioners that shell out to the `docker`/`aws` CLIs
  directly (PowerShell), keyed on a content hash of `backend/`, `data/`, `requirements.txt`
  (or `frontend/`) so an unrelated `apply` doesn't rebuild/repush unnecessarily. The
  `kreuzwerker/docker` provider is no longer a dependency of this project at all.
  **If your state still has the old `docker_image`/`docker_registry_image` resources from
  before this fix, your next `terraform init`/`apply` will still briefly need that
  provider** (to plan removing them from state) even though nothing in current config
  uses it -- expect `destroy` actions for those two resource types once, and nothing to
  worry about; they're provider-local bookkeeping, not real infrastructure.

## Known first-apply quirks

- **`module.app`'s `alb_hostname` output reads back a Kubernetes `Ingress` status** that
  only exists after the AWS Load Balancer Controller (part of EKS Auto Mode) finishes
  provisioning the ALB -- this can take a few minutes after `helm_release.app` reports
  applied. If `module.edge` fails because the hostname is still empty, wait and reapply.
- **A slow/uncached `docker build`** (heavy dependency stack: PyTorch, the LangChain
  ecosystem, crewai's transitive tree, spaCy/presidio) run over a slow connection (a VPN,
  for instance) can take 15-20+ minutes on the very first build. Now that the build runs
  via a plain `local-exec` (see above), a slow build just takes a while rather than
  erroring out on an unrelated provider-side timeout -- but it does mean `terraform apply`
  itself will appear to hang at `null_resource.backend_build_push: Still creating...` for
  that whole time, with no progress output (local-exec doesn't stream the build log to the
  Terraform CLI). A retry reuses whatever Docker layers already built successfully and is
  typically much faster -- unless the Dockerfile itself changed in between attempts, which
  invalidates the cache from that instruction onward.

## Local dev vs. Aurora

Locally, `docker-compose.yml` + `infra/sql/init/01_extensions_and_roles.sql` create the
`sql_agent_readonly` role with a fixed password matching `.env.example`. In Aurora, the
`database` module generates a random password for the same role via
`random_password.readonly_role`, and `data/seed/seed_runner.py`'s `_ensure_readonly_role`
creates the role itself from inside the cluster (see "Bugs found on the first real apply"
above for why it can't be Terraform doing this directly) using
`SQL_AGENT_DB_PASSWORD` from the app's Kubernetes Secret (see `infra/envs/dev/main.tf`) --
`backend/sql_agent/toolkit.py` reads the role name and password as two separate settings
specifically because they can't be assumed equal between these two environments.
