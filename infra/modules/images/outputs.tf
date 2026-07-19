output "backend_image" {
  value      = "${aws_ecr_repository.backend.repository_url}:${var.image_tag}"
  depends_on = [null_resource.backend_build_push]
}

output "frontend_image" {
  value      = "${aws_ecr_repository.frontend.repository_url}:${var.image_tag}"
  depends_on = [null_resource.frontend_build_push]
}
