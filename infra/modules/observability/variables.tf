variable "project_name" {
  type = string
}

variable "enable_grafana" {
  description = "Amazon Managed Grafana requires AWS IAM Identity Center (SSO) enabled account-wide -- most personal/non-Organizations AWS accounts don't have it, and aws_grafana_workspace fails outright with 'SSO is not enabled in any region' if it's missing. Default false so a first apply doesn't require that account-level prerequisite; Amazon Managed Prometheus (which doesn't need SSO) is created either way."
  type        = bool
  default     = false
}
