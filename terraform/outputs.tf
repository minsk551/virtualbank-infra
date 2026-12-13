output "capacity" {
  description = "Requested, not observed allocation."
  value       = local.capacity
}
output "deployment_mode" { value = var.deployment_mode }
output "bootstrap_login_user" { value = "vbadmin" }
output "pending_runtime_checks" {
  value = [for check, passed in var.runtime_verification : check if !passed]
}
output "node_addresses" {
  value     = { for name, vm in cloudstack_instance.node : name => vm.ip_address }
  sensitive = true
}
output "node_ids" {
  value     = { for name, vm in cloudstack_instance.node : name => vm.id }
  sensitive = true
}
output "network_id" {
  value     = local.network_id
  sensitive = true
}
