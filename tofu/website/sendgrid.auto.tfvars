# Twilio SendGrid set-up values for tofu/website. Not secret. The key is not
# here: it is TF_VAR_sendgrid_api_key in the gateway env files (key slots
# website-sendgrid-plan and website-sendgrid-apply).

# Sender Authentication of news.arcforge.au with link branding, from the
# SendGrid console on 17 Nov 2026 (account 118960914). Our own DMARC record
# (_dmarc.news.arcforge.au, main.tf) stands in for the one SendGrid suggests.
sendgrid_dns_records = [
  { name = "url7962.news.arcforge.au", value = "click.sendgrid.net" },
  { name = "118960914.news.arcforge.au", value = "sendgrid.net" },
  { name = "_acme-challenge.url7962.news.arcforge.au", value = "url7962.news.arcforge.au.4a767ed83ff78982.dcv.cloudflare.com" },
  { type = "TXT", name = "_cf-custom-hostname.url7962.news.arcforge.au", value = "1cf237bc-02bf-471f-8f65-a0368f3e2621" },
  { name = "em8421.news.arcforge.au", value = "u118960914.wl165.sendgrid.net" },
  { name = "s1._domainkey.news.arcforge.au", value = "s1.domainkey.u118960914.wl165.sendgrid.net" },
  { name = "s2._domainkey.news.arcforge.au", value = "s2.domainkey.u118960914.wl165.sendgrid.net" },
]
