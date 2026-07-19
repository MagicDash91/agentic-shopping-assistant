variable "aws_region" {
  description = "AWS region for the entire stack."
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Short name used as a prefix for all resource names."
  type        = string
  default     = "agentic-shopping-assistant"
}

variable "domain_name" {
  description = "Custom domain for the CloudFront distribution (edge module). Leave blank to use the default *.cloudfront.net domain and skip ACM/Route 53."
  type        = string
  default     = ""
}

variable "vpc_cidr" {
  description = "CIDR block for the VPC (network module)."
  type        = string
  default     = "10.42.0.0/16"
}

variable "availability_zone_count" {
  description = "Number of AZs to spread subnets/NAT gateways across."
  type        = number
  default     = 2
}

variable "aurora_min_capacity" {
  description = "Aurora Serverless v2 minimum ACUs. Kept low (demo, cost-controlled)."
  type        = number
  default     = 0.5
}

variable "aurora_max_capacity" {
  description = "Aurora Serverless v2 maximum ACUs."
  type        = number
  default     = 4
}

variable "app_image_tag" {
  description = "Tag applied to the backend/frontend images this apply builds and pushes."
  type        = string
  default     = "dev"
}

variable "deepseek_api_key" {
  description = "DeepSeek API key, stored in Secrets Manager -- never in state-visible plaintext beyond this variable's own sensitivity marking."
  type        = string
  sensitive   = true
}

variable "openrouter_api_key" {
  description = "OpenRouter API key (fallback LLM provider)."
  type        = string
  sensitive   = true
  default     = ""
}

variable "tavily_api_key" {
  description = "Tavily API key for the web_search tool."
  type        = string
  sensitive   = true
  default     = ""
}
