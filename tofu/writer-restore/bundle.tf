# Fixed source closure. No checkout, installer download or runtime code selection on the host.
locals {
  recovery_files = [
    "admit.py",
    "bridge.py",
    "check.py",
    "cloud_assignment.py",
    "cloud_cleanup.py",
    "cloud_https.py",
    "cloud_invoke.py",
    "cloud_jobs.py",
    "cloud_listener.py",
    "cloud_network.py",
    "cloud_peer.py",
    "cloud_proof.py",
    "cloud_readers.py",
    "cloud_relay.py",
    "cloud_release.py",
    "cloud_responder.py",
    "cloud_server.py",
    "cloud_signer.py",
    "cloud_transport.py",
    "dispatch_channel.py",
    "dispatch_control.py",
    "dispatch_evidence.py",
    "dispatch_fence.py",
    "dispatch_handoff.py",
    "dispatch_launch.py",
    "dispatch_socket.py",
    "dispatch_transport.py",
    "dispatch_windows.py",
    "host_registration.py",
    "host_registry.py",
    "host_registry_authority.py",
    "host_registry_pair.py",
    "host_google.py",
    "enroll.py",
    "fence_socket.py",
    "first_install.py",
    "first_inventory.py",
    "github_custody.py",
    "github_evidence.py",
    "github_inspector.py",
    "github_plan.py",
    "github_plan_role.py",
    "github_release.py",
    "github_writer.py",
    "github_writer_dispatch.py",
    "hosted_admission.py",
    "hosted_removal.py",
    "install_service.py",
    "issuer_journal.py",
    "issuer_projection.py",
    "issuer_release.py",
    "issuer_service.py",
    "job_delegation.py",
    "dispatch_jwks.py",
    "jwks_service.py",
    "kms_exchange.py",
    "openbao/approver.hcl",
    "openbao/oidc-role.json",
    "openbao/requester.hcl.tmpl",
    "pilot_engine.py",
    "pilot_owner.py",
    "pilot_removal.py",
    "plan_guard.py",
    "recovery.py",
    "release_snapshot.py",
    "removal_permit.py",
    "reply_drop.py",
    "requester_peer.py",
    "restore_barrier.py",
    "restore_collector.py",
    "restore_service.py",
    "runner_client.py",
    "service.py",
    "staff_approval.py",
    "supervised_install.py",
    "transport.py",
    "writer.py",
    "writer_control.py",
    "writer_permissions.py",
    "writer_release.py",
  ]
  recovery_bundle = jsonencode({
    for name in local.recovery_files : name => file("${path.module}/../../scripts/runner-canary/${name}")
  })
  # A missing ticket is already expired. timestamp() resolves at apply,
  # so read-only plans can compare existing resources without a bearer.
  issued = var.boot_ticket == null ? "1970-01-01T00:00:00Z" : var.boot_ticket.issued
  fresh = (
    timecmp(timestamp(), local.issued) >= 0 &&
    timecmp(timestamp(), timeadd(local.issued, "5m")) <= 0
  )
  # No live key in this preflight. Budget for the largest admitted key.
  delivery_ready = local.fresh ? var.boot_ticket != null : false
  delivery_valid = (
    (var.boot_ticket == null ? true : var.boot_ticket.digest == sha256(local.recovery_bundle)) &&
    length(base64encode(templatefile("${path.module}/cloud-init.yaml.tftpl", merge(local.boot_config, { authkey = join("", [for i in range(512) : "a"]) })))) <= 16000
  )
  boot_config = {
    tailscale_apt_key_fpr = "2596A99EAAB33821893C0A79458CA832957F5868" # gitleaks:allow (public fingerprint)
    tailscale_version     = "1.104.4"
    ticket                = var.boot_ticket == null ? "" : base64encode(jsonencode({ for k, v in var.boot_ticket : k => v if k != "digest" }))
    bundle_sha256         = sha256(local.recovery_bundle)
    installer             = base64gzip(file("${path.module}/install-recovery.py"))
    unit                  = file("${path.module}/recovery.service.in")
  }
  recovery_inputs = merge(local.boot_config, { authkey = tailscale_tailnet_key.join.key })
  key_valid       = can(regex("^tskey-auth-[A-Za-z0-9_-]{1,501}$", local.recovery_inputs.authkey))
}
