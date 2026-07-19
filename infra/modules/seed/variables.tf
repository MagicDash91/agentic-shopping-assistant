variable "project_name" {
  type = string
}

variable "namespace" {
  type    = string
  default = "default"
}

variable "backend_image" {
  type = string
}

variable "secret_name" {
  description = "Kubernetes Secret (created by module.app from Secrets Manager) providing DATABASE_URL, REDIS_URL, and API keys."
  type        = string
}

variable "database_endpoint" {
  description = "Aurora cluster endpoint -- input only so this module's Job has an explicit dependency edge on module.database, even though it reads actual connection details from the Secret at pod-start time."
  type        = string
}
