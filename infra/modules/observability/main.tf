# Amazon Managed Prometheus + Amazon Managed Grafana (PRD 12.1
# `observability` module). Metrics/tracing at the infra layer; LangSmith
# (backend/config.py LANGSMITH_* settings) covers agent-level tracing
# separately -- together they're the "agent-level and infrastructure-level
# observability" split described in PRD section 6.

resource "aws_prometheus_workspace" "this" {
  alias = "${var.project_name}-amp"
}

data "aws_iam_policy_document" "grafana_trust" {
  count = var.enable_grafana ? 1 : 0

  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["grafana.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "grafana" {
  count              = var.enable_grafana ? 1 : 0
  name               = "${var.project_name}-amg-role"
  assume_role_policy = data.aws_iam_policy_document.grafana_trust[0].json
}

data "aws_iam_policy_document" "grafana_permissions" {
  count = var.enable_grafana ? 1 : 0

  statement {
    effect = "Allow"
    actions = [
      "aps:ListWorkspaces",
      "aps:DescribeWorkspace",
      "aps:QueryMetrics",
      "aps:GetLabels",
      "aps:GetSeries",
      "aps:GetMetricMetadata",
    ]
    resources = ["*"]
  }

  statement {
    effect    = "Allow"
    actions   = ["xray:GetTraceSummaries", "xray:BatchGetTraces"]
    resources = ["*"]
  }
}

resource "aws_iam_role_policy" "grafana" {
  count  = var.enable_grafana ? 1 : 0
  name   = "${var.project_name}-amg-permissions"
  role   = aws_iam_role.grafana[0].id
  policy = data.aws_iam_policy_document.grafana_permissions[0].json
}

resource "aws_grafana_workspace" "this" {
  count                    = var.enable_grafana ? 1 : 0
  name                     = "${var.project_name}-amg"
  account_access_type      = "CURRENT_ACCOUNT"
  authentication_providers = ["AWS_SSO"]
  permission_type          = "SERVICE_MANAGED"
  role_arn                 = aws_iam_role.grafana[0].arn
  data_sources             = ["PROMETHEUS", "XRAY"]
}
