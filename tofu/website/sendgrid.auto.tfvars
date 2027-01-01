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

# Marketing Campaigns lists, one for each notify product and one for news.
# Made by Arc on 17 Nov 2026 (#1489 comment). The copy job adds each row to
# its product's list, and to News when the person ticked the news box.
sendgrid_lists = {
  personal        = "5944819a-9281-4c89-8654-6e13cfd6b082"
  "team-server"   = "527c381e-3153-4a26-ba6a-b115431f385a"
  starter         = "2dce2d12-df97-4791-b81a-e87782f5be54"
  standard        = "74ce832c-fb27-46fd-a4c1-af47f93dee5f"
  pro             = "a374a089-f345-4bed-867d-676969a5ab27"
  free            = "530db5a0-b198-4c2b-b39c-4f7ccf1e27e9"
  "own-cloud"     = "b1085f2b-3ba3-44ad-97a5-7fa2559243e0"
  enterprise      = "30ad3367-36a8-4000-812f-694f210b09b8"
  "public-signup" = "cc02f65b-bab7-4307-aa38-c0aa2efaa0c5"
  news            = "870ac1d4-c8bc-4278-af53-9716d65c75f7"
}

# The public key of the signed event webhook (https://arcforge.au/mail-events).
# Public by design: it only checks SendGrid's signature.
sendgrid_webhook_key = "MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEgH9yByTJ+DqqisFMKOkaGT3UkRZNR/Mvs3M8DAsfwJ0kJpVKB5z3ThYlxS+jk2fssAiG11kjMDBZq0ARXBtB8A=="
