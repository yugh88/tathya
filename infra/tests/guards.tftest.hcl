# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
# The team-account guards (DECISIONS 51), checked offline with mock providers: `terraform -chdir=infra test`.
mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
  mock_data "aws_availability_zones" {
    defaults = { names = ["ap-south-1a", "ap-south-1b", "ap-south-1c"] }
  }
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
  mock_data "aws_ssm_parameter" {
    defaults = { value = "ami-0123456789abcdef0", insecure_value = "ami-0123456789abcdef0" }
  }
}
mock_provider "random" {}

variables {
  owner         = "Test Owner"
  project       = "AU-SFB-Team00"
  source_bundle = "tests/empty.tar.gz"
  web_bundle    = "tests/empty.tar.gz"
}

run "allowed_defaults" {
  command = plan
}

run "gpu_instance_refused" {
  command   = plan
  variables { instance_type = "g5.xlarge" }
  expect_failures = [var.instance_type]
}

run "large_m6i_refused" {
  command   = plan
  variables { instance_type = "m6i.2xlarge" }
  expect_failures = [var.instance_type]
}

run "m6i_xlarge_allowed" {
  command   = plan
  variables {
    instance_type = "m6i.xlarge"
    ami_arch      = "x86_64"
  }
}

run "other_region_refused" {
  command   = plan
  variables { region = "us-east-1" }
  expect_failures = [var.region]
}

run "email_owner_refused" {
  command   = plan
  variables { owner = "someone@example.com" }
  expect_failures = [var.owner]
}

run "long_log_retention_refused" {
  command   = plan
  variables { log_retention_days = 30 }
  expect_failures = [var.log_retention_days]
}
