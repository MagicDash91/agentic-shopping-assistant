# Builds the backend + frontend Docker images and pushes them to ECR (PRD
# 12.1 `images` module) -- part of what lets `terraform apply` be the
# single command that builds and deploys the whole stack (PRD 12.2).
#
# This shells out to the `docker` and `aws` CLIs directly via a
# null_resource + local-exec, rather than using the `kreuzwerker/docker`
# Terraform provider's build/registry resources. That provider's Go client
# repeatedly failed against a real Windows/Docker Desktop setup with
# unrelated-looking errors -- "archive/tar: invalid tar header", "unpigz:
# corrupted -- invalid deflate data", and (recurring three separate times,
# regardless of what else changed) "unable to list Docker images: context
# deadline exceeded" -- while a plain `docker build`/`docker push` in the
# same environment works fine. The common thread is the provider's own API
# client, not the Docker daemon or the build itself, so the fix is to stop
# routing through it. local-exec has no artificial deadline of its own; it
# just waits for the command to finish, however long that takes on a slow
# connection.

data "aws_region" "current" {}

resource "aws_ecr_repository" "backend" {
  name                 = "${var.project_name}/backend"
  image_tag_mutability = "MUTABLE"
  force_delete         = true

  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecr_repository" "frontend" {
  name                 = "${var.project_name}/frontend"
  image_tag_mutability = "MUTABLE"
  force_delete         = true

  image_scanning_configuration {
    scan_on_push = true
  }
}

# Expires untagged images after 7 days on both repos -- cost control for a
# repo that gets rebuilt on every `terraform apply` during iteration.
resource "aws_ecr_lifecycle_policy" "expire_untagged" {
  for_each   = { backend = aws_ecr_repository.backend.name, frontend = aws_ecr_repository.frontend.name }
  repository = each.value

  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Expire untagged images after 7 days"
      selection = {
        tagStatus   = "untagged"
        countType   = "sinceImagePushed"
        countUnit   = "days"
        countNumber = 7
      }
      action = { type = "expire" }
    }]
  })
}

# Rebuild triggers: any change to the backend source, the shared data/
# package (both get COPY'd into the image), the Dockerfile, or
# requirements.txt should trigger a rebuild; an unrelated `terraform apply`
# with none of these changed should not rebuild/repush at all.
locals {
  backend_files = fileset("${var.repo_root}/backend", "**")
  data_files    = fileset("${var.repo_root}/data", "**")
  backend_source_hash = sha256(join("", concat(
    [for f in local.backend_files : filesha256("${var.repo_root}/backend/${f}")],
    [for f in local.data_files : filesha256("${var.repo_root}/data/${f}")],
    [filesha256("${var.repo_root}/requirements.txt")],
  )))

  frontend_files       = fileset("${var.repo_root}/frontend", "**")
  frontend_source_hash = sha256(join("", [for f in local.frontend_files : filesha256("${var.repo_root}/frontend/${f}")]))
}

resource "null_resource" "backend_build_push" {
  triggers = {
    source_hash = local.backend_source_hash
    image_tag   = var.image_tag
    repo_url    = aws_ecr_repository.backend.repository_url
  }

  provisioner "local-exec" {
    interpreter = ["PowerShell", "-Command"]
    command     = <<-EOT
      $ErrorActionPreference = "Stop"
      $repo = "${aws_ecr_repository.backend.repository_url}"
      $tag = "${var.image_tag}"
      $registry = ($repo -split "/")[0]
      # --password (not --password-stdin | pipe) deliberately: the
      # stdin-pipe form reliably 400'd on a real apply specifically when
      # run under Terraform's local-exec, while the exact same script
      # (pipe and all) worked fine typed directly into an interactive
      # PowerShell window -- pointing at a Windows pipe/handle-inheritance
      # quirk specific to a PowerShell process spawned as a *child of a
      # child* (terraform.exe -> PowerShell -> docker.exe), not an
      # encoding or credentials problem. Passing the token as a direct
      # argument sidesteps that nested pipe entirely. Exposure is limited
      # to this short-lived (~12h), registry-scoped ECR token being
      # briefly visible in this process's own argument list, not to
      # Terraform's own logs (the token is fetched at runtime, never
      # baked into the static command string Terraform prints).
      $loginPassword = aws ecr get-login-password --region ${data.aws_region.current.name}
      if ($LASTEXITCODE -ne 0) { throw "aws ecr get-login-password failed" }
      docker login --username AWS --password $loginPassword $registry
      if ($LASTEXITCODE -ne 0) { throw "docker login failed" }
      docker build -t "$($repo):$($tag)" -f "${var.repo_root}/backend/Dockerfile" "${var.repo_root}"
      if ($LASTEXITCODE -ne 0) { throw "docker build failed" }
      docker push "$($repo):$($tag)"
      if ($LASTEXITCODE -ne 0) { throw "docker push failed" }
    EOT
  }
}

resource "null_resource" "frontend_build_push" {
  triggers = {
    source_hash = local.frontend_source_hash
    image_tag   = var.image_tag
    repo_url    = aws_ecr_repository.frontend.repository_url
  }

  provisioner "local-exec" {
    interpreter = ["PowerShell", "-Command"]
    command     = <<-EOT
      $ErrorActionPreference = "Stop"
      $repo = "${aws_ecr_repository.frontend.repository_url}"
      $tag = "${var.image_tag}"
      $registry = ($repo -split "/")[0]
      # Same nested-pipe quirk as the backend build -- see its comment.
      $loginPassword = aws ecr get-login-password --region ${data.aws_region.current.name}
      if ($LASTEXITCODE -ne 0) { throw "aws ecr get-login-password failed" }
      docker login --username AWS --password $loginPassword $registry
      if ($LASTEXITCODE -ne 0) { throw "docker login failed" }
      docker build -t "$($repo):$($tag)" -f "${var.repo_root}/frontend/Dockerfile" "${var.repo_root}/frontend"
      if ($LASTEXITCODE -ne 0) { throw "docker build failed" }
      docker push "$($repo):$($tag)"
      if ($LASTEXITCODE -ne 0) { throw "docker push failed" }
    EOT
  }
}
