# Classic EKS cluster + managed node group (PRD 12.1 originally specified
# EKS Auto Mode, but its compute reconciler got permanently stuck creating
# the node instance profile on this account -- see infra/README.md's "Bugs
# found" section for the full CloudTrail-verified diagnosis: AWS's own
# eks-auto-mode-compute session created the instance profile fine but never
# even attempted the follow-up AddRoleToInstanceProfile call, reproduced
# identically across multiple fresh attempts. A classic managed node group
# sidesteps that failure mode entirely: we create the node's instance
# profile ourselves via a plain aws_iam_instance_profile resource below, no
# hidden AWS-side reconcile step involved. Trade-off: no Auto Mode-managed
# AWS Load Balancer Controller, so Ingress/ALB/CloudFront are out of scope
# for this deployment -- use `kubectl port-forward` against the frontend/
# backend Services instead (see root README).

data "aws_iam_policy_document" "cluster_trust" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["eks.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "cluster" {
  name               = "${var.project_name}-eks-cluster"
  assume_role_policy = data.aws_iam_policy_document.cluster_trust.json
}

resource "aws_iam_role_policy_attachment" "cluster_policies" {
  for_each = toset([
    "arn:aws:iam::aws:policy/AmazonEKSClusterPolicy",
  ])

  role       = aws_iam_role.cluster.name
  policy_arn = each.value
}

resource "aws_eks_cluster" "this" {
  name     = "${var.project_name}-cluster"
  role_arn = aws_iam_role.cluster.arn
  version  = var.kubernetes_version

  vpc_config {
    subnet_ids              = concat(var.private_subnet_ids, var.public_subnet_ids)
    endpoint_public_access  = true
    endpoint_private_access = true
  }

  access_config {
    authentication_mode                         = "API"
    bootstrap_cluster_creator_admin_permissions = true
  }

  # Explicitly disabled (not omitted) -- the AWS provider requires these
  # three to be set to true or false together whenever the live cluster
  # already has them configured (as this one does, from its earlier Auto
  # Mode incarnation); omitting the blocks entirely errors instead of
  # defaulting to disabled.
  compute_config {
    enabled = false
  }

  storage_config {
    block_storage {
      enabled = false
    }
  }

  kubernetes_network_config {
    elastic_load_balancing {
      enabled = false
    }
  }

  depends_on = [aws_iam_role_policy_attachment.cluster_policies]
}

# Worker node role for the managed node group below -- Terraform owns this
# role's instance profile directly (see aws_iam_instance_profile.node),
# unlike Auto Mode where AWS's own controller creates it behind the scenes.
data "aws_iam_policy_document" "node_trust" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "node" {
  name               = "${var.project_name}-eks-node"
  assume_role_policy = data.aws_iam_policy_document.node_trust.json
}

resource "aws_iam_role_policy_attachment" "node_policies" {
  for_each = toset([
    "arn:aws:iam::aws:policy/AmazonEKSWorkerNodePolicy",
    "arn:aws:iam::aws:policy/AmazonEKS_CNI_Policy",
    "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly",
  ])

  role       = aws_iam_role.node.name
  policy_arn = each.value
}

resource "aws_iam_instance_profile" "node" {
  name = "${var.project_name}-eks-node"
  role = aws_iam_role.node.name
}

resource "aws_eks_node_group" "general" {
  cluster_name    = aws_eks_cluster.this.name
  node_group_name = "${var.project_name}-ng"
  node_role_arn   = aws_iam_role.node.arn
  subnet_ids      = var.private_subnet_ids
  instance_types  = var.node_instance_types

  scaling_config {
    desired_size = var.node_desired_size
    min_size     = var.node_min_size
    max_size     = var.node_max_size
  }

  depends_on = [
    aws_iam_role_policy_attachment.node_policies,
    aws_iam_instance_profile.node,
  ]
}

# OIDC provider backing IRSA (module.iam consumes these outputs).
data "tls_certificate" "eks" {
  url = aws_eks_cluster.this.identity[0].oidc[0].issuer
}

resource "aws_iam_openid_connect_provider" "eks" {
  url             = aws_eks_cluster.this.identity[0].oidc[0].issuer
  client_id_list  = ["sts.amazonaws.com"]
  thumbprint_list = [data.tls_certificate.eks.certificates[0].sha1_fingerprint]
}
