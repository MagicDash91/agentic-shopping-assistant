output "job_name" {
  value = kubernetes_job_v1.seed.metadata[0].name
}
