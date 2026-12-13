# Authentication is read from this PowerShell process's environment.
provider "cloudstack" {
  http_get_only = false
  timeout       = 30
}
