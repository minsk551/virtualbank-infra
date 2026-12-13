terraform {
  required_version = ">= 1.7, < 2.0"
  backend "local" {}
  required_providers {
    cloudstack = { source = "cloudstack/cloudstack", version = "0.5.0" }
  }
}
