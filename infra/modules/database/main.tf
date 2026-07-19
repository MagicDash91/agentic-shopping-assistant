# Aurora PostgreSQL Serverless v2 with pgvector (PRD 12.1 `database` module).
#
# The `sql_agent_readonly` role and the pgvector extension are NOT created
# here via a `postgresql` provider, on purpose: this module only generates
# the role's random password (a local computation, no network needed) and
# lets data/seed/seed_runner.py create the actual role + extension from
# inside the cluster instead. Aurora's cluster endpoint resolves to a
# private VPC IP, and the security group only allows connections from
# within the VPC -- `terraform apply` runs on whatever machine you're
# sitting at, outside the VPC entirely, so a `postgresql` provider
# connecting directly from there can never reach it (confirmed on a real
# apply: "dial tcp 10.42.x.x:5432: i/o timeout", no VPN or retry fixes
# this, since it's not transient -- it's the security group doing exactly
# what it's supposed to). The seed Kubernetes Job (infra/modules/seed)
# already runs as a pod inside the cluster's private subnets, so it's the
# one place in this whole stack that can actually reach Aurora directly.

resource "random_password" "master" {
  length  = 32
  special = false # Aurora master passwords reject several special characters; keep it alphanumeric
}

resource "aws_db_subnet_group" "this" {
  name       = "${var.project_name}-db"
  subnet_ids = var.private_subnet_ids
}

resource "aws_security_group" "database" {
  name_prefix = "${var.project_name}-db-"
  vpc_id      = var.vpc_id

  ingress {
    description = "Postgres from within the VPC only"
    from_port   = 5432
    to_port     = 5432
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

resource "aws_rds_cluster" "this" {
  cluster_identifier = "${var.project_name}-aurora"
  engine             = "aurora-postgresql"
  engine_mode        = "provisioned"
  # No pinned engine_version: available Aurora PostgreSQL versions vary by
  # account/region and change over time (a hardcoded "15.8" 400'd with
  # "Cannot find version 15.8 for aurora-postgresql" on a real apply).
  # Omitting it lets AWS pick that account/region's current default.
  database_name          = var.database_name
  master_username        = var.master_username
  master_password        = random_password.master.result
  db_subnet_group_name   = aws_db_subnet_group.this.name
  vpc_security_group_ids = [aws_security_group.database.id]
  skip_final_snapshot    = true # demo dataset only (PRD 4.2: dummy data, no live inventory) -- torn down each session

  serverlessv2_scaling_configuration {
    min_capacity = var.min_capacity
    max_capacity = var.max_capacity
  }
}

resource "aws_rds_cluster_instance" "writer" {
  cluster_identifier = aws_rds_cluster.this.id
  instance_class     = "db.serverless"
  engine             = aws_rds_cluster.this.engine
  # engine_version intentionally omitted -- inherits the cluster's resolved
  # version automatically; pinning it here would just reintroduce the same
  # "hardcoded version doesn't exist" risk on the instance instead of the cluster.
}

# Master credentials + connection info, read by the `security` module into
# Secrets Manager and passed to the seed job (module.seed / module.app) --
# that's the only consumer that can actually open a connection with them.
resource "random_password" "readonly_role" {
  length  = 32
  special = false
}
