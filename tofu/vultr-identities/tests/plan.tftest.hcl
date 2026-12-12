# Offline, with fake providers: tofu init -backend=false && tofu test

mock_provider "vultr" {
  mock_resource "vultr_user" {
    defaults = {
      id      = "00000000-0000-4000-8000-000000000001"
      api_key = "FAKEKEYFAKEKEYFAKEKEYFAKEKEYFAKEKEY"
    }
  }
}

mock_provider "random" {}

variables {
  state_passphrase = "a-test-passphrase-that-is-long-enough-000"
}

run "three_service_users" {
  command = apply

  assert {
      condition     = length(vultr_user.service) == 12 && contains(keys(vultr_user.service), "sure-host-read") && contains(keys(vultr_user.service), "sure-host")
      error_message = "Each of the twelve registered Vultr identities gets a service user, including separate Sure plan and apply users."
  }

  assert {
    condition     = alltrue([for u in vultr_user.service : u.service_user && u.api_enabled])
    error_message = "Every identity is a service user with the API on."
  }

  assert {
    condition     = vultr_user.service["estate-read"].acl == toset(["subscriptions_view"])
    error_message = "The estate key only views servers."
  }

  assert {
    condition     = alltrue([for u in vultr_user.service : !contains(u.acl, "manage_users") && !contains(u.acl, "billing")])
    error_message = "No identity may manage users or billing."
  }

  assert {
    condition     = output.placement["wazuh-host"].env_file == "apply/wazuh-host.env" && output.placement["estate-read"].env_name == "TF_VAR_vultr_api_key"
    error_message = "Each key goes to its own stack's env file."
  }

  assert {
    condition = (
      vultr_user.service["customers-read"].acl == toset(["subscriptions_view"]) &&
      output.placement["customers-read"].env_file == "plan/customers.env" &&
      contains(vultr_user.service["customers"].acl, "firewall") &&
      output.placement["customers"].env_file == "apply/customers.env" &&
      output.placement["customers"].env_name == "TF_VAR_vultr_api_key"
    )
    error_message = "tofu/customers gets a read key for plans and a build key (with firewall, for team-cloud boxes) for applies, each as TF_VAR_vultr_api_key."
  }

  assert {
    condition     = vultr_user.service["work-gateway"].email == "vultr-work-gateway@arcforge.au" && vultr_user.service["work-gateway"].name == "svc-work-gateway"
    error_message = "Names follow svc-<identity> and vultr-<identity>@."
  }
}

run "refuses_manage_users" {
  command = plan

  variables {
    identities = {
      admin = {
        purpose  = "no"
        acl      = ["manage_users"]
        env_file = "apply/admin.env"
        env_name = "VULTR_API_KEY"
      }
    }
  }

  expect_failures = [var.identities]
}

run "plan_key_reads_only" {
  command = plan

  variables {
    identities = {
      sneaky = {
        purpose  = "no"
        acl      = ["subscriptions"]
        env_file = "plan/sneaky.env"
        env_name = "TF_VAR_vultr_api_key"
      }
    }
  }

  expect_failures = [var.identities]
}

run "env_file_stays_in_the_secrets_folder" {
  command = plan

  variables {
    identities = {
      escape = {
        purpose  = "no"
        acl      = ["subscriptions_view"]
        env_file = "../../root/.bashrc"
        env_name = "VULTR_API_KEY"
      }
    }
  }

  expect_failures = [var.identities]
}

run "one_key_per_env_file" {
  command = plan

  variables {
    identities = {
      a = {
        purpose  = "a"
        acl      = ["subscriptions"]
        env_file = "apply/same.env"
        env_name = "VULTR_API_KEY"
      }
      b = {
        purpose  = "b"
        acl      = ["subscriptions"]
        env_file = "apply/same.env"
        env_name = "VULTR_API_KEY"
      }
    }
  }

  expect_failures = [var.identities]
}
