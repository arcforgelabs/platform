"""Fail-closed subset of profile.tf -> pinned provider 5.10.0 PUT representation.

No private field names/values in failures. Empty optional containers, set ordering,
false multivalued and DISABLED omission are representation-only normalizations.
Validator integer/boolean -> string is separately counted. No unknown field loss.
"""
import copy
import json
import unicodedata


class Unsupported(ValueError):
    pass


def require(condition, code):
    if not condition:
        raise Unsupported(code)


def fields(value, allowed, code):
    require(isinstance(value, dict) and not value.keys() - allowed, code)


def string(value):
    require(isinstance(value, str) and bool(value), "unsupported-string-field")
    return value


def strings(value):
    require(isinstance(value, list), "unsupported-string-set")
    for item in value:
        string(item)
    require(len(set(value)) == len(value), "duplicate-string-set")
    return sorted(value)


def json_safe(value):
    # Provider JSON decoder uses float64; never certify silent numeric rounding.
    if isinstance(value, (float, int)) and not isinstance(value, bool):
        require(isinstance(value, int) and abs(value) <= 2**53, "unsupported-json-number")
    elif isinstance(value, list):
        for item in value:
            json_safe(item)
    elif isinstance(value, dict):
        for item in value.values():
            json_safe(item)


def annotations(value):
    fields(value, value.keys() if isinstance(value, dict) else set(), "unsupported-annotations-map")
    for key, item in value.items():
        string(key)
        require((isinstance(item, str) and not item.startswith("{")) or isinstance(item, dict), "unsupported-annotation-value")
        json_safe(item)
    return value


def nfc_strings(value):
    # cty/OpenTofu normalizes strings (including map keys) to NFC. Reject,
    # never silently rename an adopted identity or extension during PUT.
    if isinstance(value, str):
        require(unicodedata.normalize("NFC", value) == value, "unsupported-non-nfc-string")
    elif isinstance(value, dict):
        for key, item in value.items():
            nfc_strings(key)
            nfc_strings(item)
    elif isinstance(value, list):
        for item in value:
            nfc_strings(item)


# Sign-up asks for the email only (Samuel, 17 Nov 2026): profile.tf drops the
# required rules of these two names.
OPTIONAL_NAMES = ("firstName", "lastName")


def representation(profile, protect=False):
    nfc_strings(profile)
    fields(profile, {"attributes", "groups", "unmanagedAttributePolicy"}, "unsupported-profile-field")
    attrs = profile.get("attributes")
    require(isinstance(attrs, list) and len(attrs) >= 4, "incomplete-stock-attributes")
    names = [string(a.get("name")) if isinstance(a, dict) else string(None) for a in attrs]
    require(len(names) == len(set(names)), "duplicate-attribute-name")
    require({"username", "email", "firstName", "lastName"} <= set(names), "incomplete-stock-attributes")
    result = {"attributes": []}
    scalar_count = 0
    for source in attrs:
        fields(source, {"name", "displayName", "defaultValue", "multivalued", "group", "required", "permissions", "selector", "validations", "annotations"}, "unsupported-attribute-field")
        attr = {"name": source["name"]}
        for key in ("displayName", "defaultValue", "group"):
            if key in source:
                attr[key] = string(source[key])
        if "multivalued" in source:
            require(type(source["multivalued"]) is bool, "unsupported-multivalued")
            if source["multivalued"]:
                attr["multivalued"] = True
        permission = source.get("permissions")
        fields(permission, {"view", "edit"}, "unsupported-permissions")
        attr["permissions"] = {key: strings(permission.get(key)) for key in ("view", "edit")}
        require(bool(attr["permissions"]["view"] or attr["permissions"]["edit"]), "unsupported-empty-permissions")
        if protect and source["name"] in ("username", "email"):
            attr["permissions"]["edit"] = ["admin"]
        for key, allowed in (("required", {"roles", "scopes"}), ("selector", {"scopes"})):
            if key in source:
                if protect and key == "required" and source["name"] in OPTIONAL_NAMES:
                    fields(source[key], allowed, "unsupported-" + key)
                    continue
                fields(source[key], allowed, "unsupported-" + key)
                contents = {name: strings(value) for name, value in source[key].items()}
                contents = {name: value for name, value in contents.items() if value}
                if contents:
                    attr[key] = contents
        if "annotations" in source and annotations(source["annotations"]):
            attr["annotations"] = copy.deepcopy(source["annotations"])
        if "validations" in source:
            validations = source["validations"]
            require(isinstance(validations, dict), "unsupported-validations-map")
            configs = {}
            for name, config in validations.items():
                string(name)
                require(isinstance(config, dict), "unsupported-validator-config")
                configs[name] = {}
                for key, value in config.items():
                    string(key)
                    if isinstance(value, str):
                        require(not value.startswith("["), "ambiguous-validator-string")
                    elif type(value) in (int, bool):
                        json_safe(value)
                        value = str(value).lower()
                        scalar_count += 1
                    else:
                        require(isinstance(value, list) and all(isinstance(item, str) for item in value), "unsupported-validator-value")
                        json_safe(value)
                    configs[name][key] = value
            if configs:
                attr["validations"] = configs
        result["attributes"].append(attr)
    groups = profile.get("groups", [])
    require(isinstance(groups, list), "unsupported-groups")
    names = []
    for source in groups:
        fields(source, {"name", "displayHeader", "displayDescription", "annotations"}, "unsupported-group-field")
        group = {"name": string(source.get("name"))}
        names.append(group["name"])
        for key in ("displayHeader", "displayDescription"):
            if key in source:
                group[key] = string(source[key])
        if "annotations" in source and annotations(source["annotations"]):
            group["annotations"] = copy.deepcopy(source["annotations"])
        result.setdefault("groups", []).append(group)
    require(len(set(names)) == len(names), "duplicate-group-name")
    if groups:
        result["groups"].sort(key=lambda group: group["name"])
    policy = profile.get("unmanagedAttributePolicy", "DISABLED")
    require(policy in ("DISABLED", "ENABLED", "ADMIN_VIEW", "ADMIN_EDIT"), "unsupported-unmanaged-policy")
    if policy != "DISABLED":
        result["unmanagedAttributePolicy"] = policy
    return result, scalar_count


def classifications(stock, profile):
    """Only fixed labels escape; never emit extension names, paths or values."""
    counts = {}
    def changed(label):
        counts[label] = counts.get(label, 0) + 1
    original = {a["name"]: a for a in stock["attributes"]}
    adopted = {a["name"]: a for a in profile["attributes"]}
    if list(original) != [a["name"] for a in profile["attributes"] if a["name"] in original]:
        changed("stock_attribute_order")
    for name, attr in adopted.items():
        if name not in original:
            changed("extension_attribute")
        else:
            for key in original[name].keys() | attr.keys():
                if original[name].get(key) != attr.get(key):
                    changed("stock_attribute_" + key)
    if stock.get("groups") != profile.get("groups"):
        changed("groups")
    if stock.get("unmanagedAttributePolicy") != profile.get("unmanagedAttributePolicy"):
        changed("unmanaged_policy")
    return counts


def canonical_bytes(profile):
    return json.dumps(profile, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode()
