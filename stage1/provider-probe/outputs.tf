output "ubuntu_template_found" {
  value       = data.cloudstack_template.ubuntu.id != ""
  description = "Boolean only. Raw IDs can still exist in private local plan/state."
}
