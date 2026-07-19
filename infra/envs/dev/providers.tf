provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "agentic-shopping-assistant"
      Environment = "dev"
      ManagedBy   = "terraform"
    }
  }
}

# CloudFront's ACM certificate must be requested in us-east-1 regardless of
# var.aws_region (module.edge uses this alias for aws_acm_certificate only).
provider "aws" {
  alias  = "us_east_1"
  region = "us-east-1"

  default_tags {
    tags = {
      Project     = "agentic-shopping-assistant"
      Environment = "dev"
      ManagedBy   = "terraform"
    }
  }
}

# Configured against the EKS Auto Mode cluster this same `terraform apply`
# creates (module.eks), via the exec-based auth plugin so no long-lived
# kubeconfig token needs to be stored anywhere.
provider "kubernetes" {
  host                   = module.eks.cluster_endpoint
  cluster_ca_certificate = base64decode(module.eks.cluster_certificate_authority_data)

  exec {
    api_version = "client.authentication.k8s.io/v1beta1"
    command     = "aws"
    args        = ["eks", "get-token", "--cluster-name", module.eks.cluster_name, "--region", var.aws_region]
  }
}

provider "helm" {
  kubernetes {
    host                   = module.eks.cluster_endpoint
    cluster_ca_certificate = base64decode(module.eks.cluster_certificate_authority_data)

    exec {
      api_version = "client.authentication.k8s.io/v1beta1"
      command     = "aws"
      args        = ["eks", "get-token", "--cluster-name", module.eks.cluster_name, "--region", var.aws_region]
    }
  }
}
