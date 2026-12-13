# Synthetic static scan values only; not a real plan input.
zone_id          = "fixture-zone"
  template_id      = "fixture-ubuntu"
  ssh_keypair_name = "fixture-existing-key"
  network          = { mode = "existing", id = "fixture-network", offering_id = "", cidr = "192.0.2.0/24" }
  offerings = {
    edge = { id = "fixture-small", vcpu = 1, ram_mib = 2048, root_gib = 20 }
    app  = { id = "fixture-medium", vcpu = 2, ram_mib = 4096, root_gib = 20 }
    db   = { id = "fixture-medium", vcpu = 2, ram_mib = 4096, root_gib = 20 }
    ops  = { id = "fixture-medium", vcpu = 2, ram_mib = 4096, root_gib = 20 }
  }
  data_disk    = { offering_id = "fixture-custom", size_gib = 40 }
  admin_cidrs  = ["198.51.100.10/32"]
  client_cidrs = ["198.51.100.10/32"]
  remaining    = { vm = 12, vcpu = 24, ram_mib = 65536, volumes = 16, primary_gib = 360 }
  verification = {
    evidence_ref   = "SYNTHETIC_MOCK_ONLY", checked_at = "2026-12-11T00:00:00Z", sg_supported = true,
    offering_specs = true, root_resize = true, disk_customizable = true, quota_accounting = true,
    vpn_route      = true, network_reviewed = true
  }

