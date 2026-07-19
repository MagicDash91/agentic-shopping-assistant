# ElastiCache Serverless for Redis (PRD 12.1 `cache` module): sessions,
# response caching, and the per-user rate limiter (backend/app/rate_limit.py).
# Serverless rather than a provisioned node -- scales to the 50-concurrent-
# session NFR target without a fixed idle cost between demo sessions.

resource "aws_security_group" "cache" {
  name_prefix = "${var.project_name}-cache-"
  vpc_id      = var.vpc_id

  ingress {
    description = "Redis from within the VPC only"
    from_port   = 6379
    to_port     = 6379
    protocol    = "tcp"
    cidr_blocks = [var.vpc_cidr]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_elasticache_serverless_cache" "this" {
  engine             = "redis"
  name               = "${var.project_name}-cache"
  description        = "Sessions, response cache, and rate limiting for the shopping assistant"
  subnet_ids         = var.private_subnet_ids
  security_group_ids = [aws_security_group.cache.id]

  cache_usage_limits {
    data_storage {
      maximum = 2
      unit    = "GB"
    }
    ecpu_per_second {
      maximum = 5000
    }
  }
}
