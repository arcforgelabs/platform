# Combined gateway candidate — #1634

**Preparation only, for `prod-forge-gateway`.** [manifest.json](manifest.json) describes a proposed transition from the last successful [#1607](https://github.com/arcforgelabs/platform/issues/1607) source to the ordinary tools at `d7a53f63`. It is not consumed by a role, an installer or inventory. A full role at that commit **still selects `octopool-1626`**. Do not remove that selection or retry the stopped job.

## Verify offline

From this directory, in a Git checkout containing both pinned trees and their blobs, run:

```sh
python3 verify.py
python3 -B test_candidate.py -v
```

Requires Git, Python 3.11+, PyYAML, Jinja2 and (for the policy syntax tests) `/usr/sbin/visudo`. `verify.py --emit` prints the canonical JSON for comparison. It reads the two immutable Git trees, not branch tips or working copies of tool files. A missing object is an error, not a request to download. No tool, role, remote inventory or system service is run.

`tools` keys are absolute fixed paths. Each record gives the repo source, path on its shelf, installed file mode, complete SHA-256, and fixed path disposition (plain `regular` copy or literal symlink target). `both` means identical pre/target records; `null` means absent. All entries are root:root. Symlinks are checked by type, owner and link text, not by chmod. Shelf IDs follow the role's [ordered hash](../../../ansible/roles/gateway-runner/tasks/name-shelf.yml), not JSON sorting. `fixed_regular` covers non-shelf release inputs, including the operator dispatcher, template and **offline-rendered** Arc sudoers digest, and register/user-sync inputs. The render pins `ansible_managed = Ansible managed` and the Arc account; it is not a host checksum. No credentials, trust records or generated metrics are exported.

A separate [synthetic #1607 guest fixture](guest/README.md) prepares the modeled prestate for a later bounded boot. It does not run the combined role.

## What would change

| Owner / record | Candidate effect |
| --- | --- |
| Runner shelf | 45 → 46 files; `current` from `16613ed291fabe040774b454d504f9cff45e87e3` to `fdebb969e2a6d644b42e3dcb16fe0b7fd7ff0e60`. Preserve all 42 existing fixed links and three plain files; add one fixed link for `platform-stack-keys`. No deletion or mode change to any existing tool. Keep old shelves. |
| Customer helper / #1626 | Replace `platform-customer-gateway` with the ordinary combined helper, not the isolated overlay. It includes the Octopool path, the support staging behavior and the Bubblewrap diagnostic. None is invoked by this artifact. No customer install or check. |
| Certificate operator / #1628 | Replace the fixed dispatcher and Arc sudoers policy. Only new grant: `customer-bubblewrap-audit c235hc <40 lowercase hex>` dispatches the matching root `bubblewrap-audit` helper for that box through sudo. No new identity or arbitrary target. Installing the grant requires separate review; exercising it is a separate operation. |
| Stack keys / #1209 | New root-only `0700` reader; changed `platform-tofu`, `mint-token`, `linode-mint-token`, `vultr-place-keys`, `place-key`. No reader sudo rule, Agent, certificate, stack switch, key placement or mint. Require an absent cutover map; finding one is drift, not permission to delete it. |
| Register / #298 | One planned metadata row, `gateway-stack-reader-machine`. Expect one restart of the **existing** `platform-secret-register.timer`, not a change to either unit, a daemon reload or a separate service restart. Verify subsequent metrics through its owner; do not treat a source hash as metrics proof. |
| Box user sync | Preserve the #1607 SHA **plus LF**, `0644`, at the existing fixed ref. An ordinary unselected role advances the pin; this candidate explicitly does not. No timer restart or activation. |

## Preconditions and remaining work

The baseline is a **source expectation**, not a live filesystem observation. The [#1626 refusal](https://github.com/arcforgelabs/platform/issues/1626#issuecomment-7070417301) predicted register copy plus timer restart; it did not cut over. Reconcile the job and the independent forward-only `/var/lib/platform-role/installed` floor (the refused job recorded `d82c65f6…` before the check). Never substitute the #1607 user-sync pin for that floor, reset it, or use a tools job as a preview.

Before proposing an installation, its owner needs a separately reviewed admitted route and a whole-role rehearsal against the reconciled baseline. Verify exact directories, ownership, existing links and plain files, complete prestate shelf, any already-present destination, and only the existing release's narrowly verified base bytecode-cache exception. Require an absent new fixed path in the prestate. Stop on a differing render, partial shelf, unlisted action, service change or unexpected deletion; do not repair drift as part of a rehearsal. This verifier covers source identity, not host prerequisites or a check-mode recap.

Any eventual approval needs the exact reviewed cut, service and permission effects, and a newer reviewed rollback cut that restores the verified old bytes, fixed layout, policy and pin without moving the floor backward. No link swap by hand. Post-install evidence would include the complete target shelf, fixed paths and grant, unchanged pin, metrics and zero unexplained drift; the #1626 owner must accept the combined helper before treating the isolated install as superseded. [#1634](https://github.com/arcforgelabs/platform/issues/1634) does not authorize that install or a customer operation.
