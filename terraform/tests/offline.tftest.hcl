mock_provider "cloudstack" {}
variables {
  zone_id                  = "fixture-zone"
  template_id              = "fixture-ubuntu"
  deployment_mode          = "pilot"
  bootstrap_scope          = "SYNTHETIC_OFFLINE_ONLY"
  bootstrap_user_data_file = "tests/fixtures/pilot/merged-userdata.txt"
  bootstrap_receipt_file   = "tests/fixtures/pilot/bootstrap-receipt.json"
  network                  = { mode = "existing", id = "fixture-shared", offering_id = "", cidr = "192.0.2.0/24" }
  offerings = {
    edge = { id = "fixture-small", vcpu = 1, ram_mib = 2048, root_gib = 20 }
    app  = { id = "fixture-medium", vcpu = 2, ram_mib = 4096, root_gib = 20 }
    db   = { id = "fixture-medium", vcpu = 2, ram_mib = 4096, root_gib = 20 }
    ops  = { id = "fixture-medium", vcpu = 2, ram_mib = 4096, root_gib = 20 }
  }
  data_disk         = { offering_id = "fixture-custom", size_gib = 20 }
  admin_cidrs       = ["198.51.100.10/32"]
  client_cidrs      = ["198.51.100.10/32"]
  pilot_admin_cidrs = ["198.51.100.10/32"]
  remaining         = { vm = 16, vcpu = 16, ram_mib = 32768, volumes = 16, primary_gib = 240 }
  verification = {
    evidence_ref      = "SYNTHETIC_OFFLINE_ONLY", checked_at = "2026-12-11T00:00:00Z",
    sg_supported      = false, offering_specs = true, root_resize = false,
    disk_customizable = true, quota_accounting = true, vpn_route = false, network_reviewed = true
  }
}
run "pilot" {
  command = plan
  assert {
    condition     = output.capacity == { vm = 1, vcpu = 2, ram_mib = 4096, volumes = 1, primary_gib = 20 }
    error_message = "Pilot must contain exactly one Medium VM and no data disks."
  }
  assert {
    condition     = length(cloudstack_disk.data) == 0 && length(cloudstack_instance.node) == 1
    error_message = "Pilot created unexpected nodes or disks."
  }
}
run "baseline" {
  command = plan
  variables {
    deployment_mode          = "full"
    bootstrap_user_data_file = "tests/fixtures/full/merged-userdata.txt"
    bootstrap_receipt_file   = "tests/fixtures/full/bootstrap-receipt.json"
    runtime_verification     = { cloud_init = true, public_key_login = true, root_size = true, vm_route = true, source_cidrs = true, firewall = true, small_root = true }
    verification = {
      evidence_ref      = "SYNTHETIC_OFFLINE_ONLY", checked_at = "2026-12-11T00:00:00Z",
      sg_supported      = false, offering_specs = true, root_resize = true,
      disk_customizable = true, quota_accounting = true, vpn_route = true, network_reviewed = true
    }
  }
  assert {
    condition     = output.capacity == { vm = 6, vcpu = 11, ram_mib = 22528, volumes = 9, primary_gib = 180 }
    error_message = "Full baseline capacity mismatch."
  }
}
run "s2" {
  command = plan
  variables {
    deployment_mode          = "full"
    app_count                = 3
    bootstrap_user_data_file = "tests/fixtures/full/merged-userdata.txt"
    bootstrap_receipt_file   = "tests/fixtures/full/bootstrap-receipt.json"
    runtime_verification     = { cloud_init = true, public_key_login = true, root_size = true, vm_route = true, source_cidrs = true, firewall = true, small_root = true }
    verification = {
      evidence_ref      = "SYNTHETIC_OFFLINE_ONLY", checked_at = "2026-12-11T00:00:00Z",
      sg_supported      = false, offering_specs = true, root_resize = true,
      disk_customizable = true, quota_accounting = true, vpn_route = true, network_reviewed = true
    }
  }
  assert {
    condition     = output.capacity.primary_gib == 200 && output.capacity.vm == 7
    error_message = "S2 capacity must preserve the 40 GiB reserve within 240 GiB."
  }
}
run "reject_wide_pilot_ssh" {
  command = plan
  variables { pilot_admin_cidrs = ["0.0.0.0/0"] }
  expect_failures = [var.pilot_admin_cidrs]
}
run "reject_unverified_full" {
  command = plan
  variables { deployment_mode = "full" }
  expect_failures = [terraform_data.bootstrap_gate]
}
run "reject_missing_original" {
  command = plan
  variables { bootstrap_user_data_file = "tests/fixtures/does-not-exist.txt" }
  expect_failures = [terraform_data.bootstrap_gate]
}
run "reject_quota" {
  command = plan
  variables { remaining = { vm = 0, vcpu = 16, ram_mib = 32768, volumes = 16, primary_gib = 240 } }
  expect_failures = [terraform_data.capacity_gate]
}
run "reject_network_creation" {
  command = plan
  variables { network = { mode = "create", id = "", offering_id = "fixture-offering", cidr = "192.0.2.0/24" } }
  expect_failures = [var.network]
}

run "standalone_full_actual_evidence" {
  command = plan
  variables {
    deployment_mode          = "full"
    template_id              = "5e526193-3f7d-4929-bf6b-bc3360f2a3d8"
    bootstrap_strategy       = "standalone"
    bootstrap_user_data_file = "tests/fixtures/full-evidence/merged-userdata.txt"
    bootstrap_receipt_file   = "tests/fixtures/full-evidence/bootstrap-receipt.json"
    admin_cidrs              = ["192.0.2.10/32"]
    client_cidrs             = ["192.0.2.10/32"]
    storage_reserve_gib      = 20
    remaining                = { vm = 14, vcpu = 12, ram_mib = 24576, volumes = 14, primary_gib = 200 }
    runtime_verification     = { cloud_init = true, public_key_login = true, root_size = true, vm_route = true, source_cidrs = true, firewall = true, small_root = false }
    verification = {
      evidence_ref      = "SYNTHETIC_OFFLINE_ONLY", checked_at = "2026-12-12T06:27:10Z",
      sg_supported      = false, offering_specs = true, root_resize = true,
      disk_customizable = true, quota_accounting = true, vpn_route = true, network_reviewed = true
    }
  }
  assert {
    condition     = local.pilot_evidence_matches && length(cloudstack_instance.node) == 6 && length(cloudstack_disk.data) == 3
    error_message = "Full standalone must match the actual evidence and create six VMs plus three data disks."
  }
}
run "reject_standalone_full_missing_pilot" {
  command = plan
  variables {
    deployment_mode    = "full"
    bootstrap_strategy = "standalone"
  }
  expect_failures = [terraform_data.bootstrap_gate]
}

run "reject_owned_credit_exceeding_managed_total" {
  command = plan
  variables { existing_owned_capacity = { vm = 2, vcpu = 0, ram_mib = 0, volumes = 0, primary_gib = 0 } }
  expect_failures = [terraform_data.capacity_gate]
}
run "reject_negative_owned_credit" {
  command = plan
  variables { existing_owned_capacity = { vm = 0, vcpu = -1, ram_mib = 0, volumes = 0, primary_gib = 0 } }
  expect_failures = [var.existing_owned_capacity]
}
