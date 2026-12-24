# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
# TATHYA prototype on AWS ap-south-1: one small EC2 instance behind Caddy (HTTPS), a private S3 bucket reached through
# a free gateway endpoint, secrets in Parameter Store, Session Manager instead of SSH, logs in CloudWatch for 7 days.
# Deliberately absent: NAT gateway, load balancer, Elastic IP, EKS, SageMaker, OpenSearch.

data "aws_caller_identity" "me" {}

data "aws_ssm_parameter" "al2023" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-${var.ami_arch}"
}

data "aws_availability_zones" "up" {
  state = "available"
  filter { # zones only, never Local or Wavelength zones
    name   = "zone-type"
    values = ["availability-zone"]
  }
}

locals {
  name       = "tathya"
  ssm_prefix = "/tathya/prod/"
  account    = data.aws_caller_identity.me.account_id
}

# ------------------------------------------------------------------ network (free: VPC, subnet, IGW, gateway endpoint)
resource "aws_vpc" "this" {
  cidr_block           = "10.42.0.0/24"
  enable_dns_support   = true
  enable_dns_hostnames = true
  tags                 = { Name = local.name }
}

# the VPC's default security group allows nothing (nothing uses it)
resource "aws_default_security_group" "default" {
  vpc_id = aws_vpc.this.id
  tags   = { Name = "${local.name}-default-deny" }
}

resource "aws_internet_gateway" "this" {
  vpc_id = aws_vpc.this.id
  tags   = { Name = local.name }
}

resource "aws_subnet" "public" {
  vpc_id                  = aws_vpc.this.id
  cidr_block              = "10.42.0.0/26"
  availability_zone       = data.aws_availability_zones.up.names[1] # ap-south-1a had no t4g.small capacity on 24 Dec
  map_public_ip_on_launch = true # an auto-assigned public IP: no Elastic IP
  tags                    = { Name = "${local.name}-public" }
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.this.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.this.id
  }
  tags = { Name = "${local.name}-public" }
}

resource "aws_route_table_association" "public" {
  subnet_id      = aws_subnet.public.id
  route_table_id = aws_route_table.public.id
}

# S3 traffic (the bucket and the Amazon Linux package mirrors) stays on the AWS network, at no charge
resource "aws_vpc_endpoint" "s3" {
  vpc_id            = aws_vpc.this.id
  service_name      = "com.amazonaws.${var.region}.s3"
  vpc_endpoint_type = "Gateway"
  route_table_ids   = [aws_route_table.public.id]
  tags              = { Name = "${local.name}-s3" }
}

resource "aws_security_group" "web" {
  name        = "${local.name}-web"
  description = "HTTPS (and HTTP for the certificate challenge and redirect). No SSH: Session Manager only."
  vpc_id      = aws_vpc.this.id
  tags        = { Name = "${local.name}-web" }
}

resource "aws_vpc_security_group_ingress_rule" "https" {
  description       = "HTTPS to Caddy"
  security_group_id = aws_security_group.web.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
}

resource "aws_vpc_security_group_ingress_rule" "http" {
  description       = "HTTP: ACME challenge and redirect to HTTPS only"
  security_group_id = aws_security_group.web.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80
}

# Outbound web only: HTTPS for SSM, CloudWatch, S3, Secrets Manager, Lets Encrypt and npm/PyPI; HTTP for the Ubuntu
# package mirrors. DNS (VPC resolver) and time sync (169.254.169.123) are link-local, which security groups do not filter.
resource "aws_vpc_security_group_egress_rule" "https" {
  description       = "Outbound HTTPS: SSM, CloudWatch, S3, Secrets Manager, Lets Encrypt, package registries"
  security_group_id = aws_security_group.web.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
}

resource "aws_vpc_security_group_egress_rule" "http" {
  description       = "Outbound HTTP: Ubuntu package mirrors"
  security_group_id = aws_security_group.web.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80
}

# ------------------------------------------------------------------ private bucket: deploy bundles and generated outputs
resource "aws_s3_bucket" "this" {
  bucket_prefix = "${local.name}-${local.account}-"
  force_destroy = true # `terraform destroy` empties it, so nothing is left behind
}

resource "aws_s3_bucket_public_access_block" "this" {
  bucket                  = aws_s3_bucket.this.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "this" {
  bucket = aws_s3_bucket.this.id
  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "this" {
  bucket = aws_s3_bucket.this.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_policy" "tls_only" {
  bucket     = aws_s3_bucket.this.id
  depends_on = [aws_s3_bucket_public_access_block.this]
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "DenyInsecureTransport"
      Effect    = "Deny"
      Principal = "*"
      Action    = "s3:*"
      Resource  = [aws_s3_bucket.this.arn, "${aws_s3_bucket.this.arn}/*"]
      Condition = { Bool = { "aws:SecureTransport" = "false" } }
    }]
  })
}

resource "aws_s3_bucket_lifecycle_configuration" "this" {
  bucket = aws_s3_bucket.this.id
  rule {
    id     = "expire-outputs"
    status = "Enabled"
    filter {
      prefix = "outputs/"
    }
    expiration {
      days = 30
    }
  }
  rule {
    id     = "abort-incomplete-uploads"
    status = "Enabled"
    filter {}
    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

resource "aws_s3_object" "source" {
  bucket      = aws_s3_bucket.this.id
  key         = "bundle/source.tar.gz"
  source      = var.source_bundle
  source_hash = filemd5(var.source_bundle) # not etag: S3 gives multipart uploads a different ETag, a perpetual diff
}

resource "aws_s3_object" "web" {
  bucket      = aws_s3_bucket.this.id
  key         = "bundle/web.tar.gz"
  source      = var.web_bundle
  source_hash = filemd5(var.web_bundle)
}

# ------------------------------------------------------------------ secrets: SecureString, generated, never in the state
ephemeral "random_password" "jwt" {
  length  = 48
  special = false
}

resource "aws_ssm_parameter" "jwt" {
  name             = "${local.ssm_prefix}TATHYA_JWT_SECRET"
  type             = "SecureString"
  value_wo         = ephemeral.random_password.jwt.result
  value_wo_version = var.secret_version
  description      = "JWT signing secret for the TATHYA API (generated; rotate by bumping secret_version)"
}

# ------------------------------------------------------------------ logs
resource "aws_cloudwatch_log_group" "app" {
  name              = "/tathya/app"
  retention_in_days = var.log_retention_days
}

# ------------------------------------------------------------------ least-privilege instance role
data "aws_iam_policy_document" "assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "instance" {
  name_prefix        = "${local.name}-instance-"
  assume_role_policy = data.aws_iam_policy_document.assume.json
}

resource "aws_iam_role_policy_attachment" "ssm_core" { # Session Manager (no SSH, no bastion)
  role       = aws_iam_role.instance.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

data "aws_iam_policy_document" "app" {
  statement {
    sid       = "ReadDeployBundles"
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.this.arn}/bundle/*"]
  }
  statement {
    sid       = "ReadWriteOutputs"
    actions   = ["s3:PutObject", "s3:GetObject"]
    resources = ["${aws_s3_bucket.this.arn}/outputs/*"]
  }
  statement {
    sid       = "ReadOwnSecrets"
    actions   = ["ssm:GetParameter", "ssm:GetParameters"]
    resources = ["arn:aws:ssm:${var.region}:${local.account}:parameter${trimsuffix(local.ssm_prefix, "/")}/*"]
  }
  statement {
    sid       = "DecryptSecureStringViaSsm"
    actions   = ["kms:Decrypt"]
    resources = ["*"]
    condition {
      test     = "StringEquals"
      variable = "kms:ViaService"
      values   = ["ssm.${var.region}.amazonaws.com"]
    }
  }
  statement {
    sid       = "ShipLogs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams"]
    resources = ["${aws_cloudwatch_log_group.app.arn}:*"]
  }
}

resource "aws_iam_role_policy" "app" {
  name   = "tathya-app"
  role   = aws_iam_role.instance.id
  policy = data.aws_iam_policy_document.app.json
}

resource "aws_iam_instance_profile" "instance" {
  name_prefix = "${local.name}-"
  role        = aws_iam_role.instance.name
}

# ------------------------------------------------------------------ the instance
resource "aws_instance" "app" {
  ami                         = data.aws_ssm_parameter.al2023.value
  instance_type               = var.instance_type
  subnet_id                   = aws_subnet.public.id
  vpc_security_group_ids      = [aws_security_group.web.id]
  iam_instance_profile        = aws_iam_instance_profile.instance.name
  associate_public_ip_address = true
  ebs_optimized               = true
  user_data_replace_on_change = true

  lifecycle {
    # The AMI comes from the "latest AL2023" parameter; a newer image must not rebuild the running demo on the next
    # apply. A new bundle (user_data) still replaces it; take a new image with `terraform apply -replace=aws_instance.app`.
    ignore_changes = [ami]
  }

  user_data = templatefile("${path.module}/user_data.sh.tftpl", {
    bucket        = aws_s3_bucket.this.id
    region        = var.region
    ssm_prefix    = local.ssm_prefix
    log_group     = aws_cloudwatch_log_group.app.name
    domain        = var.domain
    commit        = var.commit
    caddy_version = var.caddy_version
    caddy_arch    = var.ami_arch == "arm64" ? "arm64" : "amd64"
    source_etag   = filemd5(var.source_bundle) # a new bundle replaces the instance (known at plan time)
    web_etag      = filemd5(var.web_bundle)
  })

  metadata_options {
    http_tokens                 = "required" # IMDSv2 only
    http_put_response_hop_limit = 1
  }

  root_block_device {
    volume_type           = "gp3"
    volume_size           = var.root_volume_gb
    encrypted             = true
    delete_on_termination = true
  }

  credit_specification {
    cpu_credits = "standard" # no surplus-credit charges
  }

  tags        = { Name = local.name }
  volume_tags = { Name = local.name, Owner = var.owner, Project = var.project, App = "tathya" }

  # destroyed before the log group, so the log agent cannot re-create the group after `terraform destroy`
  depends_on = [aws_cloudwatch_log_group.app, aws_iam_role_policy.app, aws_ssm_parameter.jwt, aws_vpc_endpoint.s3]
}
