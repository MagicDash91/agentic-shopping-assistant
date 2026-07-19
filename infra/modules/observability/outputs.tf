output "prometheus_workspace_endpoint" {
  value = aws_prometheus_workspace.this.prometheus_endpoint
}

output "grafana_workspace_endpoint" {
  value = var.enable_grafana ? aws_grafana_workspace.this[0].endpoint : null
}
