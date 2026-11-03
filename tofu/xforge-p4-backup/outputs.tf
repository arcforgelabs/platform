output "bucket_name" {
  value = cloudflare_r2_bucket.p4_backup.name
}

output "restic_repository" {
  value = "s3:https://${var.account_id}.r2.cloudflarestorage.com/${cloudflare_r2_bucket.p4_backup.name}/p4"
}
