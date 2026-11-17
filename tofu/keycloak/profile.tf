# The pinned provider PUTs the whole profile on create/update; read does not
# merge defaults and this resource has no importer. Never invent a live baseline.
variable "application_user_profile_json" {
  description = "Reviewed complete GET /admin/realms/arcforge/users/profile JSON. Required adoption input; no stock fallback. Only email/username edit permissions and the first/last name required rules change. See README."
  type        = string
  default     = null

  validation {
    condition = try(
      length(setsubtract(toset(keys(jsondecode(var.application_user_profile_json))), toset(["attributes", "groups", "unmanagedAttributePolicy"]))) == 0 &&
      length(jsondecode(var.application_user_profile_json).attributes) >= 4 &&
      length(distinct([for a in jsondecode(var.application_user_profile_json).attributes : a.name])) == length(jsondecode(var.application_user_profile_json).attributes) &&
      alltrue([for name in ["username", "email", "firstName", "lastName"] : contains([for a in jsondecode(var.application_user_profile_json).attributes : a.name], name)]) &&
      alltrue([for a in jsondecode(var.application_user_profile_json).attributes :
        can(a.permissions.view) && can(a.permissions.edit) &&
        length(setsubtract(toset(keys(a)), toset(["name", "displayName", "defaultValue", "multivalued", "group", "required", "permissions", "selector", "validations", "annotations"]))) == 0 &&
        length(setsubtract(toset(keys(try(a.required, {}))), toset(["roles", "scopes"]))) == 0 &&
        length(setsubtract(toset(keys(try(a.permissions, {}))), toset(["view", "edit"]))) == 0 &&
        length(setsubtract(toset(keys(try(a.selector, {}))), toset(["scopes"]))) == 0 &&
        alltrue(flatten([for config in try(a.validations, {}) : [for value in config :
          # Provider supports scalar/string-map values and JSON arrays, not objects.
          value != null && ((can(tostring(value)) && !startswith(try(tostring(value), "["), "[")) || can(tolist(value)))
        ]])) &&
        alltrue([for value in try(a.annotations, {}) :
          # Provider decodes object-prefixed strings; reject ambiguous literals.
          (startswith(jsonencode(value), "\"") && !startswith(try(tostring(value), "{"), "{")) || can(keys(value))
        ])
      ]) &&
      length(distinct([for g in try(jsondecode(var.application_user_profile_json).groups, []) : g.name])) == length(try(jsondecode(var.application_user_profile_json).groups, [])) &&
      alltrue([for g in try(jsondecode(var.application_user_profile_json).groups, []) :
        length(setsubtract(toset(keys(g)), toset(["name", "displayHeader", "displayDescription", "annotations"]))) == 0 &&
        alltrue([for value in try(g.annotations, {}) :
          (startswith(jsonencode(value), "\"") && !startswith(try(tostring(value), "{"), "{")) || can(keys(value))
        ])
      ]), false
    )
    error_message = "Adopt the complete reviewed live user-profile JSON before planning/applying. Include stock attributes and all extensions; unknown fields or annotation/validator shapes unsupported by provider 5.10.0 are refused, never discarded."
  }
}

locals {
  optional_names           = ["firstName", "lastName"]
  application_user_profile = try(jsondecode(var.application_user_profile_json), { attributes = [], groups = [] })
}

resource "keycloak_realm_user_profile" "arcforge" {
  realm_id                   = keycloak_realm.arcforge.id
  unmanaged_attribute_policy = try(local.application_user_profile.unmanagedAttributePolicy, "DISABLED")

  dynamic "attribute" {
    for_each = try(local.application_user_profile.attributes, [])
    content {
      name          = attribute.value.name
      display_name  = try(attribute.value.displayName, null)
      default_value = try(attribute.value.defaultValue, null)
      multi_valued  = try(attribute.value.multivalued, false)
      group         = try(attribute.value.group, null)
      # Sign-up asks for the email only (Samuel, 17 Nov 2026): first and last
      # name stay in the profile but are never required.
      required_for_roles  = contains(local.optional_names, attribute.value.name) ? [] : try(attribute.value.required.roles, [])
      required_for_scopes = contains(local.optional_names, attribute.value.name) ? [] : try(attribute.value.required.scopes, [])
      enabled_when_scope  = try(attribute.value.selector.scopes, [])
      annotations = { for key, value in try(attribute.value.annotations, {}) :
        key => try(tostring(value), jsonencode(value))
      }
      dynamic "permissions" {
        for_each = try([attribute.value.permissions], [])
        content {
          view = permissions.value.view
          edit = contains(["email", "username"], attribute.value.name) ? ["admin"] : permissions.value.edit
        }
      }
      dynamic "validator" {
        for_each = try(attribute.value.validations, {})
        content {
          name = validator.key
          config = { for key, value in validator.value :
            key => try(tostring(value), jsonencode(value))
          }
        }
      }
    }
  }
  dynamic "group" {
    for_each = try(local.application_user_profile.groups, [])
    content {
      name                = group.value.name
      display_header      = try(group.value.displayHeader, null)
      display_description = try(group.value.displayDescription, null)
      annotations = { for key, value in try(group.value.annotations, {}) :
        key => try(tostring(value), jsonencode(value))
      }
    }
  }

  # Provider deletion resets the profile to near-empty; do not use deletion to
  # undo ownership. A later handoff must be explicitly non-destructive.
  lifecycle {
    prevent_destroy = true
  }
}
