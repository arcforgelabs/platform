# Fixed source closure. No checkout, installer download or runtime code selection on the host.
locals {
  recovery_files = [
    "admit.py",
    "bridge.py",
    "dispatch_fence.py",
    "dispatch_transport.py",
    "enroll.py",
    "fence_socket.py",
    "first_install.py",
    "first_inventory.py",
    "github_custody.py",
    "github_inspector.py",
    "github_plan.py",
    "github_plan_role.py",
    "github_writer.py",
    "github_writer_dispatch.py",
    "hosted_admission.py",
    "hosted_removal.py",
    "install_service.py",
    "job_delegation.py",
    "openbao/oidc-role.json",
    "pilot_engine.py",
    "pilot_owner.py",
    "pilot_removal.py",
    "plan_guard.py",
    "recovery.py",
    "removal_permit.py",
    "reply_drop.py",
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
  recovery_inputs = {
    authkey               = tailscale_tailnet_key.join.key
    tailscale_apt_key_fpr = "2596A99EAAB33821893C0A79458CA832957F5868" # gitleaks:allow (public fingerprint)
    tailscale_version     = "1.104.4"
    bundle                = local.recovery_bundle
    bundle_sha256         = sha256(local.recovery_bundle)
    installer             = file("${path.module}/install-recovery.py")
    unit                  = file("${path.module}/recovery.service.in")
  }
}
