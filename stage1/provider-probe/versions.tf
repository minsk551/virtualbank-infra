terraform {
  required_version = ">= 1.5, < 2.0"
  backend "local" {
    path = "../../local-private/stage1/provider-probe.tfstate"
  }
  required_providers {
    cloudstack = {
      source  = "cloudstack/cloudstack"
      version = "0.5.0"
    }
  }
}
