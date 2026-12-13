# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
locals {
  host = var.domain != "" ? var.domain : "${replace(aws_instance.app.public_ip, ".", "-")}.sslip.io"
}

output "url" {
  description = "The demo (HTTPS; the certificate is issued on the first request after boot)."
  value       = "https://${local.host}"
}

output "status_url" {
  value = "https://${local.host}/status"
}

output "instance_id" {
  description = "For a shell: aws ssm start-session --target <instance_id> (port 22 is closed)."
  value       = aws_instance.app.id
}

output "public_ip" {
  value = aws_instance.app.public_ip
}

output "bucket" {
  value = aws_s3_bucket.this.id
}

output "log_group" {
  value = aws_cloudwatch_log_group.app.name
}
