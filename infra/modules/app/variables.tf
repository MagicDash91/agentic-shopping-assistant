variable "project_name" {
  type = string
}

variable "namespace" {
  type    = string
  default = "default"
}

variable "chart_path" {
  description = "Path to the k8s/ Helm chart, relative to the repo root."
  type        = string
}

variable "backend_image" {
  type = string
}

variable "frontend_image" {
  type = string
}

variable "irsa_role_arn" {
  type = string
}

variable "service_account_name" {
  type    = string
  default = "agentic-shopping-assistant"
}

variable "waf_web_acl_arn" {
  type = string
}

variable "secret_data" {
  description = "Key/value pairs written to a Kubernetes Secret consumed by both the app Deployment and the seed Job (env_from secret_ref)."
  type        = map(string)
  sensitive   = true
}
