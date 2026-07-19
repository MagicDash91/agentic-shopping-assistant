# Secrets Manager (app credentials) + a regional WAFv2 web ACL for the
# public ALB (PRD 12.1 `security` module). The web ACL isn't associated to
# the ALB here -- the ALB doesn't exist until the `app` module's Helm
# release creates the Ingress, which is a chicken-and-egg problem this
# project resolves the standard way: the k8s Helm chart's Ingress carries
# the `alb.ingress.kubernetes.io/wafv2-acl-arn` annotation (see
# k8s/templates/ingress.yaml), pointing at this module's `waf_web_acl_arn`
# output, so the AWS Load Balancer Controller wires the association itself
# at Ingress-creation time.

resource "aws_secretsmanager_secret" "app" {
  name                    = "${var.project_name}/app-secrets"
  recovery_window_in_days = 0 # demo project torn down each session (PRD 12.2) -- no recovery window needed
}

resource "aws_secretsmanager_secret_version" "app" {
  secret_id = aws_secretsmanager_secret.app.id
  secret_string = jsonencode({
    DEEPSEEK_API_KEY   = var.deepseek_api_key
    OPENROUTER_API_KEY = var.openrouter_api_key
    TAVILY_API_KEY     = var.tavily_api_key
    DATABASE_URL       = var.database_url
    REDIS_URL          = var.redis_url
  })
}

resource "aws_wafv2_web_acl" "public" {
  name        = "${var.project_name}-waf"
  description = "Protects the public ALB in front of the storefront chat UI/API"
  scope       = "REGIONAL"

  default_action {
    allow {}
  }

  # Baseline AWS-managed rule set: common exploits (SQLi, XSS, etc). Given
  # the SQL Agent already enforces its own read-only-role/allowlist/denylist
  # defense-in-depth (backend/sql_agent), this is a second, independent
  # layer at the network edge rather than the only SQL-injection defense.
  rule {
    name     = "aws-managed-common-rule-set"
    priority = 0

    override_action {
      none {}
    }

    statement {
      managed_rule_group_statement {
        name        = "AWSManagedRulesCommonRuleSet"
        vendor_name = "AWS"
      }
    }

    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "${var.project_name}-common-rules"
      sampled_requests_enabled   = true
    }
  }

  # Demo-scale rate limit at the edge -- independent of, and coarser than,
  # the per-user Redis limiter in backend/app/rate_limit.py.
  rule {
    name     = "rate-limit"
    priority = 1

    action {
      block {}
    }

    statement {
      rate_based_statement {
        limit              = 2000
        aggregate_key_type = "IP"
      }
    }

    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "${var.project_name}-rate-limit"
      sampled_requests_enabled   = true
    }
  }

  visibility_config {
    cloudwatch_metrics_enabled = true
    metric_name                = "${var.project_name}-waf"
    sampled_requests_enabled   = true
  }
}
