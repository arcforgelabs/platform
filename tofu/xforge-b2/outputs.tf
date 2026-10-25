# The same outputs as in arcforgelabs/infrastructure, so that the first plan
# after the state moves shows no changes. restic_key is the restic data key's
# secret: sensitive, never printed in a plan or an apply.
output "bucket_name" {
  value = b2_bucket.p4_backup.bucket_name
}

output "bucket_id" {
  value = b2_bucket.p4_backup.bucket_id
}

output "restic_key_id" {
  value = b2_application_key.p4_backup.application_key_id
}

output "restic_key" {
  value     = b2_application_key.p4_backup.application_key
  sensitive = true
}
