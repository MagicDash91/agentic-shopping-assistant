# Deploys the application Helm chart into the cluster via Terraform's helm
# provider (PRD 12.1 `app` module) -- the Secret and ServiceAccount are
# plain Kubernetes resources (not templated into the chart) so the seed
# Job (module.seed) can reference the same Secret without depending on the
# Helm release's internal template names.

resource "kubernetes_secret_v1" "app" {
  metadata {
    name      = "${var.project_name}-secrets"
    namespace = var.namespace
  }

  data = var.secret_data
}

resource "kubernetes_service_account_v1" "app" {
  metadata {
    name      = var.service_account_name
    namespace = var.namespace

    annotations = {
      "eks.amazonaws.com/role-arn" = var.irsa_role_arn
    }
  }
}

resource "helm_release" "app" {
  name      = var.project_name
  chart     = var.chart_path
  namespace = var.namespace

  # Default is 300s. EKS Auto Mode's first node launch for a brand-new
  # node pool (EC2 boot + join the cluster) plus pulling this project's
  # heavy backend image (PyTorch, LangChain/CrewAI, spaCy model) can
  # outrun that on its own, well before anything is actually wrong.
  timeout         = 900
  cleanup_on_fail = true

  values = [
    yamlencode({
      backend = {
        image = var.backend_image
      }
      frontend = {
        image = var.frontend_image
      }
      serviceAccount = {
        create = false
        name   = kubernetes_service_account_v1.app.metadata[0].name
      }
      secretName = kubernetes_secret_v1.app.metadata[0].name
      ingress = {
        wafWebAclArn = var.waf_web_acl_arn
      }
    })
  ]
}
