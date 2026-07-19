# Kubernetes Job invoked via Terraform (PRD 12.1 `seed` module): populates
# the dummy product catalog, users, orders, and reviews immediately after
# the database module applies, so no manual reseeding step is needed after
# a fresh `terraform apply` (PRD 7.3). Runs data.seed.seed_runner from the
# same backend image as the app itself -- no separate seed image to build.

resource "kubernetes_job_v1" "seed" {
  metadata {
    name      = "${var.project_name}-seed"
    namespace = var.namespace
    annotations = {
      "agentic-shopping-assistant/database-endpoint" = var.database_endpoint
    }
  }

  spec {
    backoff_limit = 2
    completions   = 1

    template {
      metadata {
        labels = {
          app = "${var.project_name}-seed"
        }
      }

      spec {
        restart_policy = "OnFailure"

        container {
          name    = "seed"
          image   = var.backend_image
          command = ["python", "-m", "data.seed.seed_runner"]

          env_from {
            secret_ref {
              name = var.secret_name
            }
          }
        }
      }
    }
  }

  wait_for_completion = true

  timeouts {
    create = "10m"
  }
}
