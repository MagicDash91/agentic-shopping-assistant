output "port_forward_hint" {
  description = "ALB/CloudFront are out of scope for this deployment (EKS Auto Mode's compute reconciler got stuck -- see infra/README.md). Use kubectl port-forward against the frontend Service to view the app."
  value       = "kubectl port-forward svc/${var.project_name}-frontend 8080:80"
}

output "cluster_name" {
  value = module.eks.cluster_name
}

output "grafana_workspace_endpoint" {
  value = module.observability.grafana_workspace_endpoint
}
