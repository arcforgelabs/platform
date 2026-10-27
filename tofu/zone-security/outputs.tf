# The DS record is public data: it goes to the registrar and into the parent
# zone, where anyone can read it.
output "ds_record" {
  description = "The DS record for VentraIP (key tag, algorithm, digest type, digest). Empty until DNSSEC is active in Cloudflare."
  value = {
    full        = cloudflare_zone_dnssec.site.ds
    key_tag     = cloudflare_zone_dnssec.site.key_tag
    algorithm   = cloudflare_zone_dnssec.site.algorithm
    digest_type = cloudflare_zone_dnssec.site.digest_type
    digest      = cloudflare_zone_dnssec.site.digest
  }
}

output "dnssec_status" {
  description = "pending until the DS record is at the registrar, then active."
  value       = cloudflare_zone_dnssec.site.status
}
