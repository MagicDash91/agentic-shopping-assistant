variable "project_name" {
  type = string
}

variable "vpc_id" {
  type = string
}

variable "private_subnet_ids" {
  type = list(string)
}

variable "min_capacity" {
  type = number
}

variable "max_capacity" {
  type = number
}

variable "database_name" {
  type    = string
  default = "ecommerce_agent"
}

variable "master_username" {
  type    = string
  default = "ecommerce"
}

variable "readonly_role_name" {
  description = "The role backend/sql_agent/toolkit.py connects as -- must match SQL_AGENT_DB_ROLE."
  type        = string
  default     = "sql_agent_readonly"
}

variable "vpc_cidr" {
  description = "Allows Postgres ingress from anywhere in the VPC. EKS Auto Mode manages its own pod/node security groups dynamically, so scoping ingress to the whole VPC CIDR (private subnets only, no public route) is simpler than chasing a specific SG id and still keeps the cluster off the public internet."
  type        = string
}
