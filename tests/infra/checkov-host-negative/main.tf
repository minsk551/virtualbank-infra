resource "cloudstack_instance" "bad" {
  security_group_ids = ["fixture-unsupported"]
}
resource "terraform_data" "security_contract" {
  input = {
    enforcement = "host_nftables"
    default_input_policy = "accept"
    service_ingress_during_boot = true
  }
}
