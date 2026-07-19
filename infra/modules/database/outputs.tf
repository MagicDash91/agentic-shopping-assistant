output "cluster_endpoint" {
  value = aws_rds_cluster.this.endpoint
}

output "database_name" {
  value = var.database_name
}

output "master_username" {
  value = var.master_username
}

output "master_password" {
  value     = random_password.master.result
  sensitive = true
}

output "readonly_role_name" {
  value = var.readonly_role_name
}

output "readonly_role_password" {
  value     = random_password.readonly_role.result
  sensitive = true
}

output "security_group_id" {
  value = aws_security_group.database.id
}
