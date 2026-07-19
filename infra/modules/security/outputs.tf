output "secret_arn" {
  value = aws_secretsmanager_secret.app.arn
}

output "waf_web_acl_arn" {
  value = aws_wafv2_web_acl.public.arn
}
