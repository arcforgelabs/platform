# Run against the pinned Sure release before opening the web app.
email = ENV.fetch("SURE_OWNER_EMAIL")
issuer = "https://accounts.arcforge.au/realms/arcforge"
provider = "openid_connect"
subject = ENV.fetch("SURE_OWNER_SUBJECT")
unless /\A[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\z/.match?(subject)
  abort "Expected the verified Keycloak subject UUID"
end

User.transaction do
  User.lock_first_user_role!
  if !User.exists? && !OidcIdentity.exists? && !Invitation.exists?
    user = User.create!(
      email: email,
      role: :super_admin,
      family: Family.new,
      skip_password_validation: true
    )
    OidcIdentity.create!(user: user, provider: provider, uid: subject, issuer: issuer, info: { email: email })
  end

  owner = User.find_sole_by(email: email)
  identity = OidcIdentity.sole
  unless User.count == 1 && owner.active? && owner.super_admin? && owner.password_digest.nil? &&
      identity.user_id == owner.id && identity.provider == provider &&
      identity.uid == subject && identity.issuer == issuer && !Invitation.exists?
    abort "The Sure account or identity does not match the authorized owner"
  end
end
