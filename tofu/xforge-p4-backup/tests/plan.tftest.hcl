# The mock plan proves the bucket contract without provider access.
mock_provider "cloudflare" {}

variables {
  state_passphrase = "test-only-passphrase-long-enough-for-plan"
}

run "backup_bucket" {
  command = plan

  assert {
    condition     = cloudflare_r2_bucket.p4_backup.name == "xforge-p4-backup" && cloudflare_r2_bucket.p4_backup.storage_class == "Standard" && cloudflare_r2_bucket.p4_backup.location == "oc"
    error_message = "The backup bucket must retain its name, storage class and location."
  }

  assert {
    condition     = output.restic_repository == "s3:https://fdc03af65091401927c0557d895df743.r2.cloudflarestorage.com/xforge-p4-backup/p4"
    error_message = "The workstation must keep the existing repository address and prefix."
  }
}
