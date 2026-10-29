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

openbao_groups = {
  staff-write   = ["samuel"]
  staff-approve = ["samuel"]
}
