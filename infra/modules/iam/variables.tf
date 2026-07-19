variable "project_name" {
  type = string
}

variable "oidc_provider_arn" {
  description = "ARN of the EKS cluster's OIDC identity provider (module.eks output)."
  type        = string
}

variable "oidc_provider_url" {
  description = "Issuer URL of the EKS cluster's OIDC identity provider, without the https:// prefix."
  type        = string
}

variable "namespace" {
  description = "Kubernetes namespace the app's service account lives in."
  type        = string
  default     = "default"
}

variable "service_account_name" {
  type    = string
  default = "agentic-shopping-assistant"
}

variable "secrets_arns" {
  description = "ARNs of the Secrets Manager secrets the app pod needs to read (module.security output)."
  type        = list(string)
}
