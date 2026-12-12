terraform {
  required_version = ">= 1.11" # write-only arguments keep the generated JWT secret out of the state file

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.7"
    }
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      Owner   = var.owner
      Project = "tathya"
    }
  }
}
