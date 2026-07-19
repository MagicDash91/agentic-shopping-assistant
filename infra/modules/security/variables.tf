variable "project_name" {
  type = string
}

variable "deepseek_api_key" {
  type      = string
  sensitive = true
}

variable "openrouter_api_key" {
  type      = string
  sensitive = true
  default   = ""
}

variable "tavily_api_key" {
  type      = string
  sensitive = true
  default   = ""
}

variable "database_url" {
  type      = string
  sensitive = true
}

variable "redis_url" {
  type = string
}
