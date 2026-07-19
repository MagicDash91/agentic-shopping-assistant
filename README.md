# Agentic AI Shopping Assistant

Production-grade agentic e-commerce chatbot for a smartphone/laptop storefront, demoed as
**Galvatron Tech**. Built per `Agentic_AI_Shopping_Assistant_PRD.md` (v3.0). LangGraph
orchestrates intent routing, a LangChain SQL Agent, hybrid RAG, CrewAI delegation, tool
use, guardrails, and memory; DeepSeek is the primary LLM (OpenRouter fallback); PostgreSQL
+ pgvector is the single data store; deployed and verified end-to-end on a real AWS
account via Terraform (Amazon EKS with a classic managed node group, Aurora, ElastiCache)
on 2026-07-19, then torn down with `terraform destroy` after screenshotting — see
[Screenshots](#screenshots) and [Status](#status).

## Tech stack

| Layer | Technology |
|---|---|
| **Frontend** | HTML / CSS / JS, Bootstrap 5.3, `marked` + `DOMPurify` (sanitized markdown rendering), native WebSocket client |
| **Backend API** | FastAPI, Uvicorn, Starlette, WebSocket + REST |
| **Orchestration** | LangGraph (12-node state machine), LangChain (SQL Agent, embeddings), CrewAI (Research / Analysis / Recommendation crews) |
| **LLM provider** | DeepSeek (primary) via `langchain-openai` `ChatOpenAI` pointed at DeepSeek's OpenAI-compatible endpoint; OpenRouter (fallback) |
| **Embeddings** | Hosted embedding API (default) with local `sentence-transformers` (`all-MiniLM-L6-v2`) as a cost-controlled, no-API-key fallback |
| **Data layer** | PostgreSQL 16 + `pgvector` (catalog, orders, reviews, RAG chunks, LangGraph checkpoints, long-term memory), SQLAlchemy 2.0 (ORM + raw SQL), Redis (sessions, cache, rate limiting) |
| **Guardrails** | Presidio (`en_core_web_sm`) for PII detection/redaction, regex-based prompt-injection detection, keyword-based output moderation, a SQL keyword denylist + query-checker |
| **Evaluation** | DeepEval (answer relevancy / faithfulness, judged by DeepSeek itself via a custom `DeepEvalBaseLLM` wrapper), a hand-rolled trajectory-similarity scorer, a 15-example golden dataset |
| **Local dev tooling** | GNU Make (`Makefile`), Docker Compose (Redis; Postgres optionally, or a native local Postgres 16 install with `pgvector` built from source) |
| **Infrastructure as Code** | Terraform (~11 modules), Helm (application chart); images built/pushed via plain `docker`/`aws` CLIs through `local-exec` (not a Terraform Docker provider) |

### AWS services (Terraform-applied and verified live on 2026-07-19, then destroyed)

| Service | Role |
|---|---|
| **Amazon EKS (classic, managed node group)** | Kubernetes cluster; originally targeted EKS Auto Mode, but its compute reconciler got permanently stuck creating the node's IAM instance profile on this account (confirmed via CloudTrail across multiple fresh attempts — see `infra/README.md`). Switched to a classic managed node group, where Terraform creates and attaches the instance profile directly |
| **Amazon Aurora PostgreSQL (Serverless v2)** | Production data store, `pgvector` enabled, plus a dedicated read-only role for the SQL Agent |
| **Amazon ElastiCache (Serverless, Redis)** | Sessions, response caching, per-user rate limiting |
| **AWS Secrets Manager** | API keys and database credentials, mounted into the app pod via IRSA |
| **Amazon ECR** | Backend/frontend container image registry |
| **AWS IAM (IRSA / OIDC)** | Scoped per-pod AWS permissions (Secrets Manager read, X-Ray write, Amazon Managed Prometheus write) — no broad node-level AWS access |
| **Amazon Managed Prometheus** | Metrics storage |
| **Amazon VPC** | Multi-AZ public/private subnets, one NAT gateway per AZ |

**Written but not exercised in this deployment:** AWS WAF, Amazon CloudFront, Route 53/ACM,
and Amazon Managed Grafana modules exist under `infra/modules/` but their wiring into
`infra/envs/dev/main.tf` was dropped for this run. Once the EKS pivot above required
recreating the cluster anyway, standing up the AWS Load Balancer Controller by hand (Auto
Mode normally installs it automatically; classic mode doesn't) was descoped to avoid a
third multi-hour debugging cycle on the same day — the app was reached instead via
`kubectl port-forward` for verification/screenshots. Grafana requires AWS IAM Identity
Center (SSO), which this account doesn't have enabled, so it's gated behind
`enable_grafana` (default `false`).

## Architecture

```mermaid
flowchart TB
    Shopper(["Shopper's browser"])

    subgraph Edge["Edge (target architecture -- not wired in the 2026-07-19 run, see caveat above)"]
        CF["CloudFront"]
        WAF["AWS WAF"]
    end

    subgraph Cluster["Amazon EKS (classic managed node group)"]
        FE["Frontend<br/>(Bootstrap + WebSocket client)"]
        BE["FastAPI backend<br/>(WebSocket /ws/chat + REST)"]
        Graph["LangGraph state graph<br/>(intent routing, RAG, SQL Agent,<br/>CrewAI, tools, guardrails, memory)"]
    end

    subgraph LLMs["LLM providers"]
        DS["DeepSeek (primary)"]
        OR["OpenRouter (fallback)"]
    end

    subgraph Data["Data layer"]
        PG[("PostgreSQL + pgvector<br/>catalog, orders, reviews,<br/>RAG chunks, checkpoints, memory")]
        Redis[("Redis<br/>sessions, cache, rate limits")]
    end

    subgraph Obs["Observability"]
        LS["LangSmith<br/>(agent-level tracing)"]
        XRay["AWS X-Ray<br/>(infra tracing)"]
        AMP["Amazon Managed<br/>Prometheus (+ optional Grafana)"]
    end

    Shopper -.target path, see caveat.-> CF --> WAF --> FE
    Shopper -->|kubectl port-forward, this run| FE
    FE <-->|WebSocket| BE
    BE --> Graph
    Graph --> DS
    Graph -.fallback.-> OR
    Graph --> PG
    Graph --> Redis
    Graph -.traces.-> LS
    BE -.metrics/traces.-> XRay
    XRay --> AMP
```

## Agent workflow (LangGraph)

Every chat turn runs through this state machine (`backend/graph/graph.py`). The SQL node
is registered as `sql_query_node` — LangGraph rejects a node name that collides with a
`ConversationState` key, and `sql_query` is also a state field this same node populates.

```mermaid
flowchart TD
    Start(["Shopper message"]) --> IR["intent_router<br/>(classify + input guardrails)"]

    IR -->|blocked| GR["guardrails"]
    IR -->|else| MR["memory_read<br/>(load confirmed preferences)"]

    MR -->|sql_query| SQL["sql_query_node<br/>(LangChain SQL Agent, read-only role)"]
    MR -->|retrieval| RET["retrieval<br/>(hybrid pgvector + keyword search)"]
    MR -->|direct_answer| DA["direct_answer"]
    MR -->|delegate_to_crew| CREW["delegate_to_crew<br/>(Research / Analysis / Recommendation)"]
    MR -->|tool_use| TOOL["tool_use<br/>(web search, calculator)"]

    RET -->|low confidence, first try| SC["self_correction<br/>(reformulate + retry once)"]
    RET -->|else| DA
    SC --> DA

    SQL --> GR
    DA --> GR
    CREW --> GR
    TOOL --> GR

    GR -->|blocked| Refusal(["End: refusal"])
    GR -->|else| MW["memory_write<br/>(detect + propose new preference)"]

    MW -->|preference proposed| HITL["hitl_interrupt<br/>(pause for shopper confirmation)"]
    MW -->|nothing proposed| EL["evaluation_logging"]
    HITL --> EL
    EL --> Done(["End: answer + product cards"])
```

## Screenshots

### Architecture (target)

![Architecture diagram](static/arc1.jpg)

This diagram shows the full PRD-target architecture. Two things changed by the time of the
actual 2026-07-19 deployment (see the AWS services table and Status section above/below for
why): EKS ran as a **classic managed node group**, not Auto Mode, and the
CloudFront/WAF edge path was **not wired up** — the app was verified via `kubectl
port-forward` instead.

### Live application

Natural-language product search through the LangChain SQL Agent, rendered as both a
markdown table and Tokopedia/Shopee-style product cards, with the LangGraph node trace for
that turn shown alongside:

![Shopping assistant chat -- SQL Agent product search result](static/s5.jpg)

![Shopping assistant chat -- resulting product cards](static/s6.JPG)

### Deployed on AWS

![Amazon EKS cluster overview -- agentic-shopping-assistant-cluster, Active](static/s2.jpg)

![EC2 -- the two t3.medium worker nodes backing the managed node group](static/s1.jpg)

![Amazon ECR -- backend and frontend image repositories](static/s3.jpg)

![Amazon Aurora PostgreSQL Serverless v2 -- agentic-shopping-assistant-aurora, Available](static/s4.jpg)

## Repository layout

```
Ecommerce-Agent/
├── README.md
├── Makefile               # install / redis / db-reset / seed / dev / run / health / deploy / destroy
├── docker-compose.yml     # Redis (+ optionally Postgres/pgvector)
├── requirements.txt
├── .env.example
├── frontend/
│   ├── index.html          # Storefront chat UI, persona picker, product-card modal
│   ├── css/style.css        # Chat bubbles, markdown tables, Tokopedia/Shopee-style product cards
│   ├── js/chat.js            # WebSocket client, card rendering, HITL confirmation toast
│   ├── Dockerfile             # nginx image (EKS only -- unused for local dev)
│   └── nginx.conf
├── backend/
│   ├── app/               # FastAPI app: main.py, WS streaming, graph_runner (REST), graph_stream (WS)
│   ├── db/                 # SQLAlchemy models, session, grants, per-user views (no migrations -- seed job creates schema)
│   ├── graph/               # LangGraph state + 12 nodes (graph/nodes/)
│   ├── crews/                # CrewAI crew and agent definitions
│   ├── sql_agent/             # SQLDatabaseToolkit config, allowlist, query checker, product-card resolution
│   ├── knowledge/               # Chunking, embeddings, hybrid retrieval (RAG)
│   ├── recommendations/          # Content-based + co-occurrence recommendation logic
│   ├── tools/                     # Tool definitions (web search, calculator)
│   ├── guardrails/                 # PII, prompt-injection, moderation, SQL safety
│   ├── memory/                      # Short-term checkpointer + long-term preference store
│   ├── evals/                        # DeepEval suite, golden dataset, trajectory scoring
│   ├── config.py, llm.py
│   └── Dockerfile
├── data/
│   └── seed/               # Deterministic catalog/user/order/review/embedding generation
├── infra/
│   ├── README.md            # Deployment steps + known first-apply quirks
│   ├── sql/init/             # Local-only: pgvector extension + sql_agent_readonly role
│   ├── modules/                # network, eks, iam, database, cache, security, images, app, seed, observability, edge
│   └── envs/dev/                 # Root Terraform module wiring every module together
└── k8s/                     # Helm chart (Terraform's helm_release deploys this)
```

## Local development

Two ways to run the database: a native local PostgreSQL 16 install (what this project has
actually been tested against), or the bundled `docker-compose.yml` Postgres. Redis always
comes from Docker Compose.

```bash
# from D:\Langsmith-main
venv/Scripts/activate
cd Ecommerce-Agent
make install

# native Postgres: create the DB + pgvector + read-only role once
make db-reset
# --- or, for the docker-compose Postgres instead: `docker compose up -d postgres` ---

make redis
make seed      # populate catalog/users/orders/reviews/embeddings (~1-2 min, cold model load)
make dev       # backend + bundled frontend, auto-reload, http://localhost:8000/
```

`make help` lists every target. The FastAPI app serves the frontend directly (mounted as
static files at `/`) — there's no separate frontend process locally. See `infra/README.md`
for the known first-`terraform apply` quirks.

### Building pgvector on Windows

The EDB PostgreSQL installer for Windows doesn't bundle the `pgvector` extension. Built it
from source once, using the MSVC toolchain (Visual Studio Build Tools with the C++
workload):

```powershell
git clone --branch v0.8.0 --depth 1 https://github.com/pgvector/pgvector.git
cd pgvector
& "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
set "PGROOT=C:\Program Files\PostgreSQL\16"
nmake /F Makefile.win
nmake /F Makefile.win install   # needs an elevated (Administrator) shell
```

The `install` step copies `vector.dll` into Postgres's `lib/` and the SQL/control files
into `share/extension/` — both under `Program Files`, hence the admin requirement. After
that, `CREATE EXTENSION vector;` works against any local database, including the one
`make db-reset` creates.

> **Known issue:** `crewai` on Python 3.12 has a historical import-time crash in
> `crewai/utilities/rpm_controller.py` (`threading.Timer|None` annotation on older
> crewai releases). If `import crewai` fails after a reinstall, patch that file's
> PrivateAttr annotations to `Optional[Any]`. Already resolved in the shared venv as of
> 2026-06-22. Also: pin `langgraph-checkpoint-postgres==2.0.25` if reinstalling deps --
> a newer version pulls a `langgraph-checkpoint` that breaks `langgraph==0.2.45` entirely.

## Environment variables

Copy `.env.example` to `.env` and fill in secrets (DeepSeek/OpenRouter API keys, Tavily
key, database URL, Redis URL). Locally these are read from `.env`; in EKS they come from
AWS Secrets Manager via the `security` Terraform module, written into a Kubernetes Secret
by the `app` module.

## Status

Fully built and verified end-to-end twice: first locally against a real PostgreSQL
database, real Redis, and a real DeepSeek API key (seeded catalog/order/review data,
natural-language product search through the SQL Agent with resulting product cards,
semantic/RAG search, CrewAI-delegated comparisons/research/recommendations, the
human-in-the-loop preference confirmation flow, and PII/moderation/prompt-injection
guardrails, all through the real WebSocket path the frontend actually uses, not just
REST) — then again on 2026-07-19 against a **live AWS account** via `terraform apply`
(see Screenshots above).

The real `apply` surfaced several account/API/environment-specific bugs that `terraform
plan` couldn't catch (full diagnosis of each in `infra/README.md`): an Aurora
`engine_version` pin that didn't exist in this account/region, an EKS Auto Mode flag
requirement, a Docker build context bug from including Terraform's own `.terraform/`
directory, the `postgresql` Terraform provider being unable to reach Aurora's private-VPC
endpoint, the `kreuzwerker/docker` provider's own API client being unreliable against this
Windows/Docker Desktop setup (replaced with plain `docker`/`aws` CLIs via `local-exec`),
and — the largest one — **EKS Auto Mode's compute reconciler permanently stuck** creating
the node's IAM instance profile, reproduced identically across multiple fresh attempts and
confirmed via CloudTrail to never even attempt the follow-up `AddRoleToInstanceProfile`
call. Auto Mode was replaced with a classic managed node group (Terraform creates and
attaches the instance profile directly, sidestepping that reconcile step entirely), at the
cost of dropping Auto Mode's automatic AWS Load Balancer Controller — the app was verified
via `kubectl port-forward` instead of a public ALB/CloudFront URL. Once verified and
screenshotted, the whole stack was torn down with `terraform destroy` to stop the bill.

**Known weak spot:** RAG retrieval relevance is mediocre on the local `sentence-transformers`
embedding fallback (no hosted embedding key configured yet) — worth revisiting with a
hosted embedding model or retrieval-threshold tuning.

Items carried over from the original PRD review:
- **User identification**: the PRD never specified an auth flow, and real login is out
  of scope for a demo storefront, so the frontend has a demo persona picker
  (`GET /api/users`) instead — a visitor picks a seeded shopper rather than logging in.
- **AWS credit ceiling**: no hard dollar ceiling was set before running `terraform apply`
  (contrast with the cheque-fraud-detector project's explicit $100 scoping). The stack sat
  mostly idle (EKS control plane, 2 NAT gateways, Aurora Serverless v2 near its 0.5 ACU
  floor, ElastiCache Serverless) for several hours during debugging before the node group
  ever ran real workloads, at a rough estimated burn rate of well under $1/hour for that
  idle stack — destroying promptly after each demo session remains the operative safeguard
  rather than a pre-set budget.
- **Public URL**: the AWS Load Balancer Controller (needed for Ingress/ALB/CloudFront in
  classic EKS mode) was descoped for this run — see the AWS services table above. Re-adding
  it is the main piece of unfinished work if a shareable public demo URL is wanted later.
