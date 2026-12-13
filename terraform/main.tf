locals {
  nodes = var.deployment_mode == "pilot" ? tomap({ pilot1 = "pilot" }) : merge(
    { edge1 = "edge", db1 = "db", db2 = "db", ops1 = "ops" },
    { for i in range(var.app_count) : "app${i + 1}" => "app" }
  )
  data_nodes = { for name, role in local.nodes : name => role if contains(["db", "ops"], role) }
  capacity = {
    vm          = length(local.nodes)
    vcpu        = sum([for role in values(local.nodes) : var.offerings[role == "pilot" ? "app" : role].vcpu])
    ram_mib     = sum([for role in values(local.nodes) : var.offerings[role == "pilot" ? "app" : role].ram_mib])
    volumes     = length(local.nodes) + length(local.data_nodes)
    primary_gib = sum([for role in values(local.nodes) : var.offerings[role == "pilot" ? "app" : role].root_gib]) + length(local.data_nodes) * var.data_disk.size_gib
  }
  network_id     = var.network.id
  tags           = { project = var.project_name, managed_by = "terraform", purpose = "synthetic-bank-lab" }
  bootstrap      = try(jsondecode(file(var.bootstrap_receipt_file)), {})
  user_data      = sensitive(try(file(var.bootstrap_user_data_file), ""))
  pilot_evidence = try(jsondecode(trimprefix(file(local.bootstrap.pilot_runtime_evidence.evidence_file), "\uFEFF")), {})
  pilot_evidence_matches = try(
    filesha256(local.bootstrap.pilot_runtime_evidence.evidence_file) == local.bootstrap.pilot_runtime_evidence.sha256 &&
    local.pilot_evidence.stage == "T05" && local.pilot_evidence.status == "PILOT_RUNTIME_PASS" &&
    local.pilot_evidence.public_key_login == true && local.pilot_evidence.remote_ssh_verified == true &&
    local.pilot_evidence.firewall == true && local.pilot_evidence.firewall_service == true &&
    local.pilot_evidence.ssh_service == true && local.pilot_evidence.password_auth_enabled == false &&
    local.pilot_evidence.nologin_present == false && local.pilot_evidence.cloud_init_status == "done" &&
    local.pilot_evidence.cloud_init_exit_code == 0 && local.pilot_evidence.bootstrap_marker == "BOOTSTRAP_FINISHED" &&
    local.pilot_evidence.system_state == "running" && local.pilot_evidence.root_size == true &&
    local.pilot_evidence.root_disk_bytes == 21474836480 &&
    toset(var.admin_cidrs) == toset([local.pilot_evidence.observed_peer_cidr]) &&
    alltrue([for o in values(var.offerings) : o.root_gib == 20]), false
  )
}
resource "terraform_data" "capacity_gate" {
  input = local.capacity
  lifecycle {
    precondition {
      condition = alltrue([
        alltrue([for name, owned in var.existing_owned_capacity : owned <= local.capacity[name]]),
        local.capacity.vm <= var.remaining.vm + var.existing_owned_capacity.vm,
        local.capacity.vcpu <= var.remaining.vcpu + var.existing_owned_capacity.vcpu,
        local.capacity.ram_mib <= var.remaining.ram_mib + var.existing_owned_capacity.ram_mib,
        local.capacity.volumes <= var.remaining.volumes + var.existing_owned_capacity.volumes,
        local.capacity.primary_gib + var.storage_reserve_gib <= var.remaining.primary_gib + var.existing_owned_capacity.primary_gib
      ])
      error_message = "Requested total minus verified owned allocations plus reserve exceeds current available quota."
    }
  }
}
resource "terraform_data" "bootstrap_gate" {
  input = {
    mode                       = var.deployment_mode
    userdata_sha256            = sha256(local.user_data)
    bootstrap_strategy         = var.bootstrap_strategy
    original_preserved         = try(local.bootstrap.original_preserved, false)
    linked_userdata_overridden = try(local.bootstrap.linked_userdata_overridden, false)
    runtime_verified           = try(local.bootstrap.runtime_verified, false)
  }
  lifecycle {
    precondition {
      condition     = var.verification.offering_specs && var.verification.quota_accounting && var.verification.network_reviewed
      error_message = "Offering, quota scope/units and selected network must be reviewed before planning."
    }
    precondition {
      condition = length(local.user_data) > 0 && try(
        local.bootstrap.status == "PREPARED_NOT_EXECUTED" &&
        local.bootstrap.userdata_sha256 == sha256(local.user_data) &&
        (
          (var.bootstrap_strategy == "preserve" && local.bootstrap.original_preserved) ||
          (var.bootstrap_strategy == "standalone" && (var.deployment_mode == "pilot" || local.pilot_evidence_matches) &&
            try(local.bootstrap.bootstrap_strategy, "preserve") == "standalone" &&
            local.bootstrap.original_preserved == false &&
            try(local.bootstrap.linked_userdata_overridden, false) == true &&
            try(local.bootstrap.template_policy, "") == "ALLOWOVERRIDE" &&
            local.bootstrap.original_format == "standalone-cloud-config" &&
          local.bootstrap.runtime_verified == false)
        ) &&
        local.bootstrap.template_id == var.template_id &&
        local.bootstrap.scope == var.bootstrap_scope &&
        tolist(local.bootstrap.admin_cidrs) == sort(tolist(var.deployment_mode == "pilot" ? var.pilot_admin_cidrs : var.admin_cidrs)), false
      )
      error_message = "Require matching bootstrap receipt; full standalone additionally requires hashed actual pilot evidence and matching observed source/root size."
    }
    precondition {
      condition = var.deployment_mode == "pilot" || (
        alltrue([for name, passed in var.runtime_verification : passed if name != "small_root"]) &&
        var.verification.root_resize && var.verification.vpn_route &&
        var.verification.disk_customizable && length(var.admin_cidrs) > 0 && length(var.client_cidrs) > 0
      )
      error_message = "Full deployment requires pilot runtime evidence and VM-visible source CIDRs."
    }
  }
}
resource "terraform_data" "security_contract" {
  input = {
    enforcement                 = "host_nftables"
    deployment_mode             = var.deployment_mode
    service_ingress_during_boot = false
    bootstrap_admin_cidrs       = var.deployment_mode == "pilot" ? var.pilot_admin_cidrs : var.admin_cidrs
    source_status               = var.deployment_mode == "pilot" ? "CANDIDATE_REQUIRES_VM_OBSERVATION" : "PILOT_VERIFIED"
    bootstrap_user              = "vbadmin"
    role_service_sources        = { app = ["edge", "ops"], db = ["app", "db", "ops"], ops = ["app"], edge = ["client"] }
    default_input_policy        = "drop"
    ipv6_service_ingress        = false
  }
}
# Reuse the provided Shared Network. No network or SG creation/attachment on DKU.
resource "cloudstack_instance" "node" {
  for_each         = local.nodes
  name             = "${var.project_name}-${each.key}"
  display_name     = "${var.project_name}-${each.key}"
  zone             = var.zone_id
  template         = var.template_id
  service_offering = var.offerings[each.value == "pilot" ? "app" : each.value].id
  root_disk_size   = var.offerings[each.value == "pilot" ? "app" : each.value].root_gib
  network_id       = local.network_id
  user_data        = sensitive(replace(replace(local.user_data, "__VB_NODE__", each.key), "__VB_ROLE__", each.value))
  expunge          = false
  tags             = merge(local.tags, { role = each.value, node = each.key })
  lifecycle {
    # UserData is a creation-time bootstrap. Updating it in provider 0.5.0 stops/restarts a VM.
    # Existing hosts are configured explicitly through the role deployment scripts.
    ignore_changes = [user_data]
  }
  depends_on = [terraform_data.capacity_gate, terraform_data.bootstrap_gate, terraform_data.security_contract]
}
resource "cloudstack_disk" "data" {
  for_each           = local.data_nodes
  name               = "${var.project_name}-${each.key}-data"
  zone               = var.zone_id
  disk_offering      = var.data_disk.offering_id
  size               = var.data_disk.size_gib
  virtual_machine_id = cloudstack_instance.node[each.key].id
  attach             = true
  device_id          = 1
  reattach_on_change = false
  shrink_ok          = false
  tags               = merge(local.tags, { role = each.value, node = each.key })
}
