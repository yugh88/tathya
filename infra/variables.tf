# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
variable "owner" {
  description = "Owner tag on every resource: the team member's name, as the organisers' guide asks (not an email address)."
  type        = string
  validation {
    condition     = length(trimspace(var.owner)) > 0 && !strcontains(var.owner, "@")
    error_message = "owner must be a name, not empty and not an email address."
  }
}

variable "project" {
  description = "Project tag on every resource: the team name (for example AU-SFB-TeamNN), as the organisers' guide asks."
  type        = string
  validation {
    condition     = length(trimspace(var.project)) > 0
    error_message = "project (the team name) must be set."
  }
}

variable "region" {
  description = "AWS region. Mumbai keeps the data in India; the team account blocks every other region."
  type        = string
  default     = "ap-south-1"
  validation {
    condition     = var.region == "ap-south-1"
    error_message = "The team account allows ap-south-1 (Mumbai) only."
  }
}

variable "instance_type" {
  description = "t4g.small (Graviton, arm64) by default; t3.small also works if ami_arch is x86_64."
  type        = string
  default     = "t4g.small"
  validation { # the team account's allowed EC2 types; GPU and larger types are blocked
    condition     = can(regex("^(t2|t3|t3a|t4g)\\.[a-z0-9]+$|^(m5|m6i|c5)\\.(large|xlarge)$", var.instance_type))
    error_message = "Allowed: t2, t3, t3a, t4g families, or m5 / m6i / c5 in large or xlarge only."
  }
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
  validation { # the guide: short retention (3 to 7 days) on log groups
    condition     = var.log_retention_days >= 1 && var.log_retention_days <= 7
    error_message = "Keep log retention between 1 and 7 days."
  }
}

variable "secret_version" {
  description = "Bump to rotate the generated JWT secret (the API also accepts the previous one if you set it)."
  type        = number
  default     = 1
}
