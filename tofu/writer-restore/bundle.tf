# Fixed source closure. No checkout, installer download or runtime code selection on the host.
locals {
  recovery_files = [
    "dispatch_fence.py",
    "enroll.py",
    "fence_socket.py",
    "first_install.py",
    "first_inventory.py",
    "github_custody.py",
    "github_inspector.py",
    "github_plan.py",
    "github_plan_role.py",
    "install_service.py",
    "job_delegation.py",
    "openbao/oidc-role.json",
    "pilot_owner.py",
    "recovery.py",
    "restore_barrier.py",
    "restore_service.py",
    "supervised_install.py",
    "writer_control.py",
    "writer_permissions.py",
    "writer_release.py",
  ]
  recovery_bundle = jsonencode({
    for name in local.recovery_files : name => file("${path.module}/../../scripts/runner-canary/${name}")
  })
  recovery_boot = templatefile("${path.module}/cloud-init.yaml.tftpl", {
    authkey               = tailscale_tailnet_key.join.key
    tailscale_apt_key_fpr = "2596A99EAAB33821893C0A79458CA832957F5868" # gitleaks:allow (public fingerprint)
    tailscale_version     = "1.104.4"
    bundle                = local.recovery_bundle
    bundle_sha256         = sha256(local.recovery_bundle)
    installer             = file("${path.module}/install-recovery.py")
    unit                  = file("${path.module}/recovery.service.in")
  })
}
