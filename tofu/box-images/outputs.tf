output "image" {
  description = "The snapshot to name in versions.yaml box_images.team-cloud (step 4 of docs/plans/box-images.md), with its size. Null at stage off."
  value = local.keep ? {
    name        = var.image
    snapshot_id = vultr_snapshot.image[0].id
    size_bytes  = vultr_snapshot.image[0].size
  } : null
}

output "first_boot" {
  description = "The test's two starts. Compare them with the creation times OpenTofu prints for vultr_instance.builder (stock) and vultr_instance.probe (from the image)."
  value = local.build ? {
    builder_created = vultr_instance.builder[0].date_created
    probe_created   = vultr_instance.probe[0].date_created
    probe_stopped   = data.vultr_instance.probe_done[0].power_status
  } : null
}
