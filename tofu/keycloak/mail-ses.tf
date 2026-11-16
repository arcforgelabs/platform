# Sign-in mail through Amazon SES in Sydney (Samuel chose SES, 16 Nov 2026).
#
# Why: Keycloak can send mail only by SMTP. Cloudflare Email Service accepts
# SMTP on port 465 only, and Linode closes 25, 465 and 587 on new accounts,
# so the first set-up email timed out. SES also listens on 2587 (STARTTLS)
# and 2465 (implicit TLS), which host mail blocks do not cover. So a
# Keycloak on any host can send with no port request.
#
# What: one sending identity (the sign-in host, the same sender as today),
# Easy DKIM seal keys and a bounce subdomain as Cloudflare name records, a
# configuration set that suppresses bounced and complaining addresses and
# sends events to an SNS topic, and one IAM user that can only send from
# var.mail_from, from prod-keycloak's addresses. Its SMTP password goes
# straight into the realm (main.tf, local.smtp); it sits in this stack's
# encrypted state, as the Cloudflare mail token does today.
#
# Off (var.ses_enabled false): nothing here exists and the AWS provider makes
# no call. The DMARC record on the sign-in host is p=reject, so mail_relay
# moves to ses only after SES reads the seal and bounce records back.

locals {
  ses        = var.ses_enabled ? 1 : 0
  ses_region = "ap-southeast-2"
  smtp = var.mail_relay == "ses" ? {
    host     = "email-smtp.${local.ses_region}.amazonaws.com"
    port     = "2587"
    ssl      = false
    starttls = true
    username = try(aws_iam_access_key.keycloak_smtp[0].id, "")
    password = try(aws_iam_access_key.keycloak_smtp[0].ses_smtp_password_v4, "")
    } : {
    host     = "smtp.mx.cloudflare.net"
    port     = "465"
    ssl      = true
    starttls = false
    username = "api_token"
    password = var.mail_token
  }
  mail_from_domain = "bounce.${var.issuer_host}"
}

# Plan-time guard: the switch needs the SES side, and the SES side needs its
# account, its session and the box addresses.
resource "terraform_data" "mail_relay_guard" {
  input = var.mail_relay

  lifecycle {
    precondition {
      condition     = var.mail_relay == "cloudflare" || var.ses_enabled
      error_message = "mail_relay = ses needs ses_enabled = true, applied and read back first."
    }
    precondition {
      condition     = !var.ses_enabled || (var.aws_mail_account_id != "" && var.aws_mail_session != "" && length(var.keycloak_source_ips) > 0)
      error_message = "ses_enabled needs aws_mail_account_id, a one-hour aws_mail_session (scripts/aws/ses-mail place) and keycloak_source_ips."
    }
  }
}

data "aws_caller_identity" "mail" {
  count = local.ses
}

# Events (bounce, complaint, reject) go to one topic; Samuel's address
# subscribes. Bounced and complaining addresses are suppressed, so Keycloak
# cannot keep mailing them and raise the account's bounce rate.
resource "aws_sns_topic" "mail_events" {
  count = local.ses
  name  = "keycloak-mail-events"
}

resource "aws_sns_topic_policy" "mail_events" {
  count = local.ses
  arn   = aws_sns_topic.mail_events[0].arn
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "SesPublishesOwnAccountEvents"
      Effect    = "Allow"
      Principal = { Service = "ses.amazonaws.com" }
      Action    = "sns:Publish"
      Resource  = aws_sns_topic.mail_events[0].arn
      Condition = { StringEquals = { "AWS:SourceAccount" = data.aws_caller_identity.mail[0].account_id } }
    }]
  })
}

resource "aws_sns_topic_subscription" "mail_events_email" {
  count     = var.ses_enabled && var.samuel_email != "" ? 1 : 0
  topic_arn = aws_sns_topic.mail_events[0].arn
  protocol  = "email"
  endpoint  = var.samuel_email
}

resource "aws_sesv2_configuration_set" "signin" {
  count                  = local.ses
  configuration_set_name = "keycloak-signin"

  delivery_options {
    tls_policy = "REQUIRE"
  }
  reputation_options {
    reputation_metrics_enabled = true
  }
  suppression_options {
    suppressed_reasons = ["BOUNCE", "COMPLAINT"]
  }
}

resource "aws_sesv2_configuration_set_event_destination" "signin" {
  count                  = local.ses
  configuration_set_name = aws_sesv2_configuration_set.signin[0].configuration_set_name
  event_destination_name = "keycloak-mail-events"

  event_destination {
    enabled              = true
    matching_event_types = ["BOUNCE", "COMPLAINT", "REJECT", "RENDERING_FAILURE", "DELIVERY_DELAY"]
    sns_destination {
      topic_arn = aws_sns_topic.mail_events[0].arn
    }
  }

  depends_on = [aws_sns_topic_policy.mail_events]
}

# The sign-in host is the identity, as with Cloudflare: mail stays
# noreply@accounts.arcforge.au. Easy DKIM gives three keys that Amazon turns
# over by itself. Every message uses the configuration set by default.
resource "aws_sesv2_email_identity" "signin" {
  count                  = local.ses
  email_identity         = var.issuer_host
  configuration_set_name = aws_sesv2_configuration_set.signin[0].configuration_set_name

  dkim_signing_attributes {
    next_signing_key_length = "RSA_2048_BIT"
  }

  lifecycle {
    precondition {
      condition     = endswith(var.mail_from, "@${var.issuer_host}")
      error_message = "The sender must be on the SES identity."
    }
  }
}

# Bounces return to bounce.<sign-in host>, so the sender record (SPF) is
# checked on our own subdomain and lines up with the From address (DMARC).
# If its MX record ever fails, SES falls back to its own bounce domain; the
# DKIM seal still lines up, so DMARC still passes.
resource "aws_sesv2_email_identity_mail_from_attributes" "signin" {
  count                  = local.ses
  email_identity         = aws_sesv2_email_identity.signin[0].email_identity
  mail_from_domain       = local.mail_from_domain
  behavior_on_mx_failure = "USE_DEFAULT_VALUE"
}

# Name records on child names of the sign-in host, so its tunnel record
# stays. Easy DKIM always returns three tokens.
resource "cloudflare_dns_record" "ses_dkim" {
  count   = var.ses_enabled ? 3 : 0
  zone_id = data.cloudflare_zone.site.zone_id
  name    = "${aws_sesv2_email_identity.signin[0].dkim_signing_attributes[0].tokens[count.index]}._domainkey.${var.issuer_host}"
  type    = "CNAME"
  content = "${aws_sesv2_email_identity.signin[0].dkim_signing_attributes[0].tokens[count.index]}.dkim.amazonses.com"
  ttl     = 300
  proxied = false
  comment = "Amazon SES seal key for sign-in mail (tofu/keycloak mail-ses.tf)"
}

resource "cloudflare_dns_record" "ses_bounce_mx" {
  count    = local.ses
  zone_id  = data.cloudflare_zone.site.zone_id
  name     = local.mail_from_domain
  type     = "MX"
  content  = "feedback-smtp.${local.ses_region}.amazonses.com"
  priority = 10
  ttl      = 300
  proxied  = false
  comment  = "Amazon SES bounce return for sign-in mail (tofu/keycloak mail-ses.tf)"
}

resource "cloudflare_dns_record" "ses_bounce_spf" {
  count   = local.ses
  zone_id = data.cloudflare_zone.site.zone_id
  name    = local.mail_from_domain
  type    = "TXT"
  content = "\"v=spf1 include:amazonses.com -all\""
  ttl     = 300
  proxied = false
  comment = "Amazon SES sender record for sign-in mail (tofu/keycloak mail-ses.tf)"
}

# The Keycloak mail user: send only, only as var.mail_from, only through this
# identity and configuration set, only from prod-keycloak. No console
# password. Its access key exists only to make the SMTP password.
resource "aws_iam_user" "keycloak_smtp" {
  count = local.ses
  name  = "keycloak-ses-smtp"
  path  = "/keycloak-mail/"
}

resource "aws_iam_user_policy" "keycloak_smtp" {
  count = local.ses
  name  = "send-signin-mail"
  user  = aws_iam_user.keycloak_smtp[0].name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid      = "SendSignInMailOnly"
      Effect   = "Allow"
      Action   = "ses:SendRawEmail"
      Resource = [aws_sesv2_email_identity.signin[0].arn, aws_sesv2_configuration_set.signin[0].arn]
      Condition = {
        StringEquals = { "ses:FromAddress" = var.mail_from }
        IpAddress    = { "aws:SourceIp" = var.keycloak_source_ips }
      }
    }]
  })
}

resource "terraform_data" "smtp_key_rotation" {
  count = local.ses
  input = var.smtp_key_rotation
}

resource "aws_iam_access_key" "keycloak_smtp" {
  count = local.ses
  user  = aws_iam_user.keycloak_smtp[0].name

  lifecycle {
    replace_triggered_by = [terraform_data.smtp_key_rotation]
  }
}
