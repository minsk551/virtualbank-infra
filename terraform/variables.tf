variable "project_name" {
  type    = string
  default = "virtualbank"
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,23}$", var.project_name))
    error_message = "Use a short project-owned prefix."
  }
}
variable "deployment_mode" {
  type    = string
  default = "pilot"
  validation {
    condition     = contains(["pilot", "full"], var.deployment_mode)
    error_message = "Choose pilot or full."
  }
}
variable "zone_id" { type = string }
variable "template_id" { type = string }
variable "ssh_keypair_name" {
  type        = string
  default     = null
  description = "Legacy compatibility input; no provider keypair registration or attachment is used."
}
variable "app_count" {
  type    = number
  default = 2
  validation {
    condition     = contains([1, 2, 3], var.app_count)
    error_message = "App count must be 1, 2 or 3."
  }
}
variable "network" {
  type = object({ mode = string, id = string, offering_id = string, cidr = string })
  validation {
    condition     = var.network.mode == "existing" && length(var.network.id) > 0 && can(cidrnetmask(var.network.cidr))
    error_message = "Reuse the verified existing Shared Network."
  }
}
variable "offerings" {
  type = map(object({ id = string, vcpu = number, ram_mib = number, root_gib = number }))
  validation {
    condition = alltrue([for role in ["edge", "app", "db", "ops"] : contains(keys(var.offerings), role)]) && alltrue([
      for o in values(var.offerings) : length(o.id) > 0 && o.vcpu > 0 && o.ram_mib > 0 && o.root_gib > 0
    ])
    error_message = "All role offerings require verified IDs/CPU/RAM and positive requested root sizes."
  }
}
variable "data_disk" {
  type = object({ offering_id = string, size_gib = number })
  validation {
    condition     = length(var.data_disk.offering_id) > 0 && var.data_disk.size_gib > 0
    error_message = "Require disk offering and positive size."
  }
}
variable "admin_cidrs" {
  type    = set(string)
  default = []
  validation {
    condition     = alltrue([for c in var.admin_cidrs : can(cidrnetmask(c)) && try(tonumber(split("/", c)[1]) >= 24, false)])
    error_message = "Admin sources must be IPv4 /24 or narrower; full mode requires nonempty."
  }
}
variable "client_cidrs" {
  type    = set(string)
  default = []
  validation {
    condition     = alltrue([for c in var.client_cidrs : can(cidrnetmask(c)) && try(tonumber(split("/", c)[1]) >= 24, false)])
    error_message = "Client sources must be IPv4 /24 or narrower; full mode requires nonempty."
  }
}
variable "pilot_admin_cidrs" {
  type        = set(string)
  default     = []
  description = "Tentative local VPN hosts, not a claim about VM-visible source or SNAT."
  validation {
    condition     = alltrue([for c in var.pilot_admin_cidrs : can(cidrnetmask(c)) && try(tonumber(split("/", c)[1]) == 32, false)])
    error_message = "Pilot candidates must be IPv4 /32 hosts."
  }
}
variable "remaining" {
  type = object({ vm = number, vcpu = number, ram_mib = number, volumes = number, primary_gib = number })
  validation {
    condition     = alltrue([for v in values(var.remaining) : v >= 0])
    error_message = "Current available quota must be known and nonnegative."
  }
}
variable "storage_reserve_gib" {
  type    = number
  default = 40
  validation {
    condition     = var.storage_reserve_gib >= 20
    error_message = "Preserve at least 20 GiB; later growth experiments need a separate capacity review."
  }
}
variable "existing_owned_capacity" {
  type        = object({ vm = number, vcpu = number, ram_mib = number, volumes = number, primary_gib = number })
  default     = { vm = 0, vcpu = 0, ram_mib = 0, volumes = 0, primary_gib = 0 }
  description = "Already allocated capacity verified against current cloud inventory and this deployment's Terraform state. New deployments use zero."
  validation {
    condition     = alltrue([for n in values(var.existing_owned_capacity) : n >= 0 && floor(n) == n])
    error_message = "Existing owned allocations must be verified nonnegative whole units."
  }
}
variable "verification" {
  type = object({
    evidence_ref = string, checked_at = string, sg_supported = bool, offering_specs = bool,
    root_resize  = bool, disk_customizable = bool, quota_accounting = bool, vpn_route = bool, network_reviewed = bool
  })
  validation {
    condition     = length(var.verification.evidence_ref) > 0 && can(timeadd(var.verification.checked_at, "0s"))
    error_message = "Record evidence and valid timestamp. False facts stay false."
  }
}
variable "bootstrap_user_data_file" {
  type    = string
  default = "../local-private/T04/bootstrap/merged-userdata.txt"
}
variable "bootstrap_receipt_file" {
  type    = string
  default = "../local-private/T04/bootstrap/bootstrap-receipt.json"
}
variable "bootstrap_scope" {
  type    = string
  default = "ACTUAL_SOLID_INPUTS"
  validation {
    condition     = contains(["ACTUAL_SOLID_INPUTS", "SYNTHETIC_OFFLINE_ONLY"], var.bootstrap_scope)
    error_message = "Unknown bootstrap provenance."
  }
}
variable "runtime_verification" {
  type = object({
    cloud_init = bool, public_key_login = bool, root_size = bool,
    vm_route   = bool, source_cidrs = bool, firewall = bool, small_root = bool
  })
  default = {
    cloud_init = false, public_key_login = false, root_size = false,
    vm_route   = false, source_cidrs = false, firewall = false, small_root = false
  }
  description = "Pilot evidence only. Do not set true merely to pass a plan."
}

variable "bootstrap_strategy" {
  type        = string
  default     = "preserve"
  description = "Standalone replaces template UserData. Full mode requires matching actual pilot evidence; new VMs remain runtime-unverified."
  validation {
    condition     = contains(["preserve", "standalone"], var.bootstrap_strategy)
    error_message = "Choose preserve or standalone explicitly."
  }
}
