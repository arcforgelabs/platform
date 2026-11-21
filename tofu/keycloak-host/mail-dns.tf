# DNS records for sign-in mail through Amazon SES in Sydney (Samuel chose
# SES, 16 Nov 2026; tofu/keycloak mail-ses.tf has the Keycloak switch).
# They sit here, next to the sign-in host's own record, because this stack's
# key already has DNS Write on the zone. All are on child names of the
# sign-in host, so its tunnel record stays.

variable "ses_dkim_tokens" {
  type        = list(string)
  description = "The three Easy DKIM tokens that `scripts/aws/ses-mail setup` prints. Public (they are in DNS). Empty: no SES records."
  # arcforge-mail account, ses-mail setup 16 Nov 2026 (Arc Deploy record).
  default = ["bmoxnfhvxeonokg7gdwvrcebfgxrsewi", "i6akaagvqwxacf24nxkqsknpo3be3pz2", "xx33mioige4lnetkjd4phhclgiktudai"]

  validation {
    condition     = length(var.ses_dkim_tokens) == 0 || (length(var.ses_dkim_tokens) == 3 && alltrue([for t in var.ses_dkim_tokens : can(regex("^[a-z0-9]{32}$", t))]))
    error_message = "Give all three DKIM tokens (32 lower-case letters and digits each), or none."
  }
}

locals {
  ses_records      = length(var.ses_dkim_tokens) == 3
  mail_from_domain = "bounce.${var.hostname}"
}

# Easy DKIM: three CNAMEs. Amazon turns the keys over by itself.
resource "cloudflare_dns_record" "ses_dkim" {
  count   = local.ses_records ? 3 : 0
  zone_id = data.cloudflare_zone.site.zone_id
  name    = "${var.ses_dkim_tokens[count.index]}._domainkey.${var.hostname}"
  type    = "CNAME"
  content = "${var.ses_dkim_tokens[count.index]}.dkim.amazonses.com"
  ttl     = 300
  proxied = false
  comment = "Amazon SES seal key for sign-in mail (tofu/keycloak-host mail-dns.tf)"
}

# Bounces return to bounce.<sign-in host>, so the sender record (SPF) is
# checked on our own subdomain and lines up with the From address (DMARC).
resource "cloudflare_dns_record" "ses_bounce_mx" {
  count    = local.ses_records ? 1 : 0
  zone_id  = data.cloudflare_zone.site.zone_id
  name     = local.mail_from_domain
  type     = "MX"
  content  = "feedback-smtp.ap-southeast-2.amazonses.com"
  priority = 10
  ttl      = 300
  proxied  = false
  comment  = "Amazon SES bounce return for sign-in mail (tofu/keycloak-host mail-dns.tf)"
}

resource "cloudflare_dns_record" "ses_bounce_spf" {
  count   = local.ses_records ? 1 : 0
  zone_id = data.cloudflare_zone.site.zone_id
  name    = local.mail_from_domain
  type    = "TXT"
  content = "\"v=spf1 include:amazonses.com -all\""
  ttl     = 300
  proxied = false
  comment = "Amazon SES sender record for sign-in mail (tofu/keycloak-host mail-dns.tf)"
}
