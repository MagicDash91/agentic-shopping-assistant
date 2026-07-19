output "cloudfront_domain_name" {
  value = aws_cloudfront_distribution.this.domain_name
}

output "public_url" {
  value = var.domain_name != "" ? "https://${var.domain_name}" : "https://${aws_cloudfront_distribution.this.domain_name}"
}
