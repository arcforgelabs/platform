# prod-forge-gateway (cert role prod-forge-gateway): the first client.
#
# It manages its own svc-* secrets engines and svc-* policies, and secrets
# under secret/. It cannot change sign-in (auth methods and roles), its own
# policy, the default policy, other mounts' settings, the seal or raw
# storage. So the gateway cannot give itself more than this, and it cannot
# make the audit log record secrets in clear text (a mount's
# audit_non_hmac_* settings are set by tuning it). A change to sign-in needs a
# person: a root token from the recovery key (scripts/openbao/staff-setup.sh),
# revoked after use. scripts/openbao/test-local.sh checks these rules.
path "secret/*" {
  capabilities = ["create", "read", "update", "patch", "delete", "list"]
}

# Vendor parent keys: a mint job reads one only after a
# person in staff-approve approves it with a YubiKey sign-in. The approval
# lasts 5 minutes. OpenBao 2.7.3 enforces a single use of the approved wrapping
# token. The mint job still revokes its own token and attempts to revoke the
# wrapping token on exit (scripts/cloudflare/mint-token --master openbao,
# platform#221).
path "kv-admin/data/*" {
  capabilities = ["read"]
  control_group = {
    ttl = "5m"
    factor "staff-approval" {
      controlled_capabilities = ["read"]
      identity {
        group_names = ["staff-approve"]
        approvals   = 1
      }
    }
  }
}

# Job-device tokens belong to a separate identity group admitted ONLY on these
# exact two reads, never on the wildcard parent namespace above.
path "kv-admin/data/cloudflare/master" {
  capabilities = ["read"]
  control_group = {
    ttl = "5m"
    factor "staff-approval" {
      controlled_capabilities = ["read"]
      identity {
        group_names = ["staff-approve", "mint-parent-approve"]
        approvals = 1
      }
    }
  }
}

path "kv-admin/data/linode/parent" {
  capabilities = ["read"]
  control_group = {
    ttl = "5m"
    factor "staff-approval" {
      controlled_capabilities = ["read"]
      identity {
        group_names = ["staff-approve", "mint-parent-approve"]
        approvals = 1
      }
    }
  }
}

# The Twilio parent Main API key (scripts/twilio/twilio-box; register row
# twilio-platform-key). Same one-approval read as the Linode parent.
path "kv-admin/data/twilio/parent" {
  capabilities = ["read"]
  control_group = {
    ttl = "5m"
    factor "staff-approval" {
      controlled_capabilities = ["read"]
      identity {
        group_names = ["staff-approve", "mint-parent-approve"]
        approvals = 1
      }
    }
  }
}

# Machine certificates: the gateway issues a machine's first
# certificate from pki-machines/ (ansible/roles/openbao-agent). Each pki role
# issues one name only. The CA and the roles are root-only
# (configure-staff.sh), so the gateway cannot add a name or a new way in.
path "pki-machines/issue/*" {
  capabilities = ["update"]
}

# The canary: scripts/openbao/init.sh puts one secret
# under secret/break-glass/. No job reads it. Wazuh pages on any request to
# that path, and this deny makes a gateway that tries fail as well.
path "secret/data/break-glass/*" {
  capabilities = ["deny"]
}

path "secret/metadata/break-glass/*" {
  capabilities = ["deny"]
}

path "sys/mounts" {
  capabilities = ["read"]
}

# Only engines the gateway mounts itself, named svc-*.
path "sys/mounts/svc-*" {
  capabilities = ["create", "read", "update", "delete"]
}

# No tuning of any other secrets engine (secret/, sys/, cubbyhole/ ...).
path "sys/mounts/+/tune" {
  capabilities = ["deny"]
}

# No tuning or change of any auth mount, by either API path.
path "sys/mounts/auth/*" {
  capabilities = ["deny"]
}

path "sys/auth/*" {
  capabilities = ["deny"]
}

path "sys/policies/acl" {
  capabilities = ["list"]
}

path "sys/policies/acl/svc-*" {
  capabilities = ["create", "read", "update", "delete", "list"]
}

path "sys/storage/raft/snapshot" {
  capabilities = ["read"]
}

path "sys/health" {
  capabilities = ["read"]
}

path "sys/raw/*" {
  capabilities = ["deny"]
}

path "sys/storage/raft/snapshot-force" {
  capabilities = ["deny"]
}

# Read only peer configuration for the fixed three-voter check. This endpoint
# requires the sudo API capability, not a shell grant.
path "sys/storage/raft/configuration" {
  capabilities = ["read", "sudo"]
}

# #756 reserved section. Only installed, approved placement/mint scripts use
# this writer. The runtime Agent uses stack-key-reader, never this policy.
path "kv-platform/data/stacks/+/plan" { capabilities = ["create", "read", "update"] }
path "kv-platform/data/stacks/+/apply" { capabilities = ["create", "read", "update"] }

# Retired Claude transfer. Keep metadata cleanup available to the gateway.
path "secret/data/handoff/claude-link" {
  capabilities = ["deny"]
}
