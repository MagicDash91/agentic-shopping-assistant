# Full stack, one apply / one destroy (PRD 12.2): network -> eks -> iam ->
# database -> cache -> security -> images -> app -> seed -> observability
# -> edge. Module call order below follows this dependency chain; Terraform
# resolves the actual graph from references, this ordering is just for
# readability.

module "network" {
  source = "../../modules/network"

  project_name            = var.project_name
  vpc_cidr                = var.vpc_cidr
  availability_zone_count = var.availability_zone_count
}

module "eks" {
  source = "../../modules/eks"

  project_name       = var.project_name
  vpc_id             = module.network.vpc_id
  private_subnet_ids = module.network.private_subnet_ids
  public_subnet_ids  = module.network.public_subnet_ids
}

module "database" {
  source = "../../modules/database"

  project_name       = var.project_name
  vpc_id             = module.network.vpc_id
  private_subnet_ids = module.network.private_subnet_ids
  vpc_cidr           = var.vpc_cidr
  min_capacity       = var.aurora_min_capacity
  max_capacity       = var.aurora_max_capacity
}

module "cache" {
  source = "../../modules/cache"

  project_name       = var.project_name
  vpc_id             = module.network.vpc_id
  private_subnet_ids = module.network.private_subnet_ids
  vpc_cidr           = var.vpc_cidr
}

module "security" {
  source = "../../modules/security"

  project_name       = var.project_name
  deepseek_api_key   = var.deepseek_api_key
  openrouter_api_key = var.openrouter_api_key
  tavily_api_key     = var.tavily_api_key
  database_url       = "postgresql+psycopg2://${module.database.master_username}:${module.database.master_password}@${module.database.cluster_endpoint}:5432/${module.database.database_name}"
  redis_url          = module.cache.redis_url
}

module "iam" {
  source = "../../modules/iam"

  project_name      = var.project_name
  oidc_provider_arn = module.eks.oidc_provider_arn
  oidc_provider_url = module.eks.oidc_provider_url
  secrets_arns      = [module.security.secret_arn]
}

module "images" {
  source = "../../modules/images"

  project_name = var.project_name
  image_tag    = var.app_image_tag
  repo_root    = abspath("${path.module}/../../..")
}

module "app" {
  source = "../../modules/app"

  project_name    = var.project_name
  chart_path      = abspath("${path.module}/../../../k8s")
  backend_image   = module.images.backend_image
  frontend_image  = module.images.frontend_image
  irsa_role_arn   = module.iam.app_role_arn
  waf_web_acl_arn = module.security.waf_web_acl_arn

  secret_data = {
    # Read-write: the app's own connection (models, seeding, checkpoints,
    # conversation logging). The SQL Agent never uses this -- it connects
    # separately, as the read-only role below.
    DATABASE_URL = "postgresql+psycopg2://${module.database.master_username}:${module.database.master_password}@${module.database.cluster_endpoint}:5432/${module.database.database_name}"
    REDIS_URL    = module.cache.redis_url

    DEEPSEEK_API_KEY   = var.deepseek_api_key
    OPENROUTER_API_KEY = var.openrouter_api_key
    TAVILY_API_KEY     = var.tavily_api_key

    # SQL Agent's dedicated read-only role (backend/sql_agent/toolkit.py
    # builds its own connection URL from DATABASE_URL's host/db plus these
    # two, since the role's random Terraform-generated password can't be
    # assumed to equal its name the way local dev's docker-compose setup does.
    SQL_AGENT_DB_ROLE     = module.database.readonly_role_name
    SQL_AGENT_DB_PASSWORD = module.database.readonly_role_password
  }
}

module "seed" {
  source = "../../modules/seed"

  project_name      = var.project_name
  backend_image     = module.images.backend_image
  secret_name       = "${var.project_name}-secrets"
  database_endpoint = module.database.cluster_endpoint

  depends_on = [module.app]
}

module "observability" {
  source = "../../modules/observability"

  project_name = var.project_name
}
