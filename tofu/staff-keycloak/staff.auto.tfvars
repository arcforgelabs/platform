# One entry per person. Before Linode step D, check each email against the
# Linode user list (GET /v4/account/users, read only): they must match
# exactly.
staff = {
  samuel = {
    email      = "samuel@arcforge.au"
    first_name = "Samuel"
    last_name  = "Rodda"
  }
}

# Master realm admins: the only people who can make a 15-minute admin token.
master_admins = {
  samuel = {
    email      = "samuel@arcforge.au"
    first_name = "Samuel"
    last_name  = "Rodda"
  }
}

# OpenBao groups (platform#220): put keys (never read them back), and approve
# a gateway read of a vendor parent key.
openbao_groups = {
  staff-write   = ["samuel"]
  staff-approve = ["samuel"]
}

# One reviewed full-role operation on prod-forge-gateway, for Samuel.
gateway_role_approval_enabled = true

# Separate credential for the native support SSH approval flow.
support_ssh_approval_client_enabled = true

# Dedicated approval client for the attended one-box runner pilot (#2059).
runner_canary_approval_client_enabled = true
