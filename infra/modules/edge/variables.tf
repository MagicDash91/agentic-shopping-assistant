variable "project_name" {
  type = string
}

variable "domain_name" {
  description = "Custom domain for the public frontend. Empty string skips ACM/Route 53 and uses the default *.cloudfront.net domain."
  type        = string
  default     = ""
}

variable "origin_domain_name" {
  description = "Hostname of the ALB (or other origin) CloudFront forwards requests to -- output of module.app once the Helm release's Ingress/Service creates it. Passed in rather than looked up here to keep this module independent of the k8s provider."
  type        = string
}
