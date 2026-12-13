# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
variable "owner" {
  description = "Value of the Owner tag on every resource (a team or role name; not an email address)."
  type        = string
}

variable "region" {
  description = "AWS region. Mumbai keeps the data in India."
  type        = string
  default     = "ap-south-1"
}

variable "instance_type" {
  description = "t4g.small (Graviton, arm64) by default; t3.small also works if ami_arch is x86_64."
  type        = string
  default     = "t4g.small"
}

variable "ami_arch" {
  description = "arm64 for t4g, x86_64 for t3."
  type        = string
  default     = "arm64"
}

variable "root_volume_gb" {
  type    = number
  default = 20
}

variable "domain" {
  description = "Host name for HTTPS. Empty: <public-ip>.sslip.io, which needs no DNS setup (it changes if the instance is stopped and started)."
  type        = string
  default     = ""
}

variable "source_bundle" {
  description = "Source tarball built by `make aws-bundle` (git archive of HEAD plus the public filings)."
  type        = string
  default     = "../build/aws/source.tar.gz"
}

variable "web_bundle" {
  description = "Next.js standalone build from `make aws-bundle`."
  type        = string
  default     = "../build/aws/web.tar.gz"
}

variable "commit" {
  description = "Git commit the bundle was built from (shown on /health)."
  type        = string
  default     = ""
}

variable "caddy_version" {
  type    = string
  default = "2.10.2"
}

variable "log_retention_days" {
  type    = number
  default = 7
}

variable "secret_version" {
  description = "Bump to rotate the generated JWT secret (the API also accepts the previous one if you set it)."
  type        = number
  default     = 1
}
