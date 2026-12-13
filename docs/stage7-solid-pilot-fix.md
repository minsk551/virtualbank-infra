# Solid Cloud pilot revision — stage 7 inputs and deploy code

## Status

This revision removes unsupported SG resources and makes a real one-VM plan preparable without claiming deployment success.
The source project on D: was inspected, not changed by this session. Apply-SolidPilotFix.ps1 installs only the manifest-listed changes after a full conflict preview and backup.
No apply, destroy, cloud changes, Git changes, SSH login or private-key read was performed.

## Confirmed inputs

Personal account, no Project. Current available quota: VM16 / vCPU16 / RAM32768MiB / volumes16 / Primary240GiB.
DKU is Advanced, SG disabled. Reuse Shared Network [NETWORK_VALUE_REDACTED], gateway [NETWORK_VALUE_REDACTED].
DHCP/DNS/UserData are supplied by VirtualRouter. No cloud firewall service is assumed.
The PC has VPN [NETWORK_VALUE_REDACTED]. This is only a pilot SSH source candidate, not proof of VM-visible source or SNAT behavior.
No registered CloudStack keypair. Only the local .pub file is read for explicit vbadmin creation.

## What changed

- Default mode pilot: one Medium VM, requested root20GiB, no data disk, no application services.
- Full baseline: Edge1/App2/DB2/Ops1, roots120GiB + data60GiB = 180GiB, plus reserve40GiB = 220GiB.
- S2 App3: roots140GiB + data60GiB = 200GiB, plus reserve40GiB = 240GiB.
- Current quota applies to resources already allocated too. Re-query available quota after any pilot apply before a full plan; do not reuse the original zero-usage quota unchanged.
- Pilot and full use separate protected backend paths. There is no automatic pilot destruction or migration.
- No CloudStack network creation or SG creation/attachment. No registered keypair is referenced.
- Bootstrap firewall defaults to drop, permits DHCP/ICMP/established/loopback and explicit narrow SSH hosts only.
- Runtime role firewall permits edge:443 from client CIDRs, app:8443 from edge/ops /32, db:5432 from app/db/ops /32, ops:6380 from app /32.
- Docker deployment uses host networking. Apply each role firewall before starting its services. Do not publish bridge-mode ports.
- Firewall replacement is a single nftables transaction for table inet virtualbank. Other tables are untouched.
- The 120-second deployment watchdog restores the previous default-deny table; it does not remove protection.
- Egress remains allowed; this is not a claim of least-privilege outbound filtering.

## Original UserData preservation

The saved listTemplates response confirms:
template [RESOURCE_ID_REDACTED]
linked UserData [RESOURCE_ID_REDACTED]
name init-password-with-mirror, policy ALLOWOVERRIDE.

The original BODY was not available locally, and this session has no process API credentials.
Do not claim its mirror/password contents have been inspected or executed.
Prepare-SolidPilot.py performs only listTemplates/listUserData using existing process credentials and keeps raw UserData under local-private.
It checks association/policy and source hash before composition.
For cloud-config it preserves apt/mirror settings and original list prefixes, appends the public-key user/files/finalizer, and explicitly hardens SSH.
Conflicting vbadmin or project write_files paths are rejected.
For a shell script it preserves the original as the first MIME script part and installs nftables in the finalizer after the original mirror setup.
No original UserData is executed on the development PC. API/password content is never printed by the helper.
The bootstrap receipt says PREPARED_NOT_EXECUTED, never runtime verified.
The original can contain local bootstrap passwords; do not upload its body, merged UserData, state, plan or plan JSON.

## Install and prepare a real pilot plan

Run in a NORMAL PowerShell with the existing VPN and process authentication. No administrator shell or ACL change is required.

    & 'C:\workspace\virtualbank-solid-pilot-fix\Apply-SolidPilotFix.ps1' -Apply
    $project = 'D:\College\Uni.3-2\[Infra]_Final_Task'
    & "$project\scripts\Plan-Solid.ps1" -VarFile "$project\local-private\T04\actual.tfvars" -Mode pilot -Python "$project\.venv\Scripts\python.exe"

The installer checks all current hashes before any file writes and backs up every replaced file.
A conflict stops installation; do not force it. Compare the reported path first.
Plan-Solid.ps1 fetches and composes the linked original UserData, selects a separate pilot backend, produces a plan and runs four plan policies.
It never executes apply/destroy. It refuses synthetic input markers and debug/CLI-injection environment variables.
If process credentials are absent, use the already-existing local Set-SolidCredentials.ps1 in that PowerShell; never paste key values into chat.
Only sanitized-summary.json may be returned. Keep all other plan/UserData files local-private.
If the shared UserData cannot be read by API, stop before overriding it. Export that body's content locally from the console if available; operator contact is not a requirement.

## After HUMAN plan review and separately authorized pilot apply

Not executed in this revision. Check:
- actual root size, cloud-init completion and original mirror setup;
- vbadmin public-key SSH and disabled password/root SSH;
- host firewall table, IPv4/IPv6 service denial and reboot persistence;
- actual VM-visible source using existing connection/server logs, not only the PC route;
- SNAT/address stability, approved admin/client CIDRs;
- no application/database service exposed during bootstrap.

Gateway ping is not a VM SSH/HTTPS success.
A failed /32 SSH attempt may reflect SNAT. Do not widen to [NETWORK_VALUE_REDACTED]; inspect via the cloud console and observed logs.
If console recovery is not available, stop before applying any pilot plan. This session has not verified recovery access.
Use actual pilot evidence to update the runtime flags and verified source lists before full planning.
Small/Edge root20GiB remains a tracked post-deployment check, not a prerequisite that can only be resolved by an impossible predeployment test.
The full deployment still requires the common pilot root/key/cloud-init/route/source/firewall checks.
No success flags are changed by file generation.

## Validation and limits

See evidence/T04/solid-pilot-fix/validation-summary.json and evidence/T04/solid-pilot-fix/mock-plan-summary.json for actual local results.
Terraform mock tests use SYNTHETIC_OFFLINE_ONLY fixtures and do not contact Solid Cloud.
The host policies reject broad SSH, unauthorized DB source roles, missing default-deny bootstrap, unsupported SG and destroy/replace.
Checkov includes intentional negative cases for both legacy and host controls.
Windows PowerShell scripts are syntax-checked.
Bash/Linux cloud-init schema/nft syntax runtime checks are not passed: local Git Bash is denied and Docker daemon access is denied.
Remote CI is configured but not executed. The actual Solid plan is not generated in this session because process credentials are absent.
The unused legacy terraform/cloud-init/base.yaml.tftpl is not a bootstrap input anymore; Prepare-SolidPilot.py constructs the preserved payload.

## Observed implementation error

During this revision a receipt CIDR tuple was compared directly to a Terraform list, rejecting a valid mock plan.
The guard now converts the decoded array with tolist before comparison; pilot/full/S2 and all negative mock tests pass.


Current status is docs/stage67-handoff.md (2026-12-12). The actual pilot plan used standalone; original UserData was not preserved. Operational IDs/addresses in this historical narrative are redacted.
