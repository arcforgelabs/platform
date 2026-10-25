# restic_secret_access_key is the restic data key's secret: sensitive, never
# printed in a plan or an apply. Read it once from a root shell on the
# gateway (README.md, Hand the key to the workstation).
output "bucket_name" {
  value = cloudflare_r2_bucket.p4_backup.name
}

output "restic_repository" {
  value = "s3:https://${var.account_id}.r2.cloudflarestorage.com/${cloudflare_r2_bucket.p4_backup.name}/p4"
}

output "restic_access_key_id" {
  value = cloudflare_account_token.p4_backup.id
}

output "restic_secret_access_key" {
  value     = sha256(cloudflare_account_token.p4_backup.value)
  sensitive = true
}
