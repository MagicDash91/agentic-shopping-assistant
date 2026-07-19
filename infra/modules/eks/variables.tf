variable "project_name" {
  type = string
}

variable "vpc_id" {
  type = string
}

variable "private_subnet_ids" {
  type = list(string)
}

variable "public_subnet_ids" {
  type = list(string)
}

variable "kubernetes_version" {
  type    = string
  default = "1.31"
}

# Classic managed node group sizing (PRD 12.1 originally called for EKS Auto
# Mode, but its compute reconciler got permanently stuck at the
# instance-profile-creation step on this account -- see infra/README.md's
# "Bugs found" section. A classic managed node group sidesteps that: we
# create and attach its instance profile ourselves via Terraform, with no
# hidden AWS-side reconcile step to get stuck on. Cost-conscious sizing for
# a demo session, not production load.
variable "node_instance_types" {
  type    = list(string)
  default = ["t3.medium"]
}

variable "node_desired_size" {
  type    = number
  default = 2
}

variable "node_min_size" {
  type    = number
  default = 1
}

variable "node_max_size" {
  type    = number
  default = 3
}
