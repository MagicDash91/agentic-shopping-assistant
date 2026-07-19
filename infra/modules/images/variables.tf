variable "project_name" {
  type = string
}

variable "image_tag" {
  type = string
}

variable "repo_root" {
  description = "Absolute path to the repository root, so Docker build contexts resolve regardless of where `terraform apply` is run from."
  type        = string
}
