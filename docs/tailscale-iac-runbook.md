# Runbook: Tailscale policy under OpenTofu (YubiKey-guarded)

Design: [`tailscale-iac-yubikey-design.md`](tailscale-iac-yubikey-design.md).  
Scripts: [`scripts/tailscale/`](../scripts/tailscale/).

**Never** run live plan/apply from a cloud agent. Live steps are Samuel on
**prod-forge-gateway** (or workstation apply if he chose that alternative).
**Never** rename `steep-queen-0096`. **No** secrets in git, issues, PRs, or logs.

---

## 0. Preconditions

- [ ] Design accepted (PR #134 / successor).
- [ ] Read-only OAuth client exists (`policy_file:read` + required
      `devices:core:read` + `devices:posture_attributes:read`) in BWS.
- [ ] Write OAuth client **not** yet used for apply; inventory of old keys started.
- [ ] Three YubiKeys enrolled (age + FIDO2) per `scripts/yubikey-setup.sh`.

---

## 1. Export (Samuel, gateway)

```bash
# On prod-forge-gateway, with read-only token or OAuth in the environment
# (do not paste secrets into shell history if avoidable; prefer env file 0600).
sudo -u samuel mkdir -p /var/tmp/tailscale-export
cd /path/to/platform   # checkout of main or the scripts branch
scripts/tailscale/export-live --out /var/tmp/tailscale-export/$(date +%F)
```

Copy the export directory off-box for review (policy + devices). Do not commit
tokens.

---

## 2. Diff and reconcile

```bash
# On workstation, against the candidate policy file (after #100 rebase or
# the reconciled path):
scripts/tailscale/diff-policy \
  --export /path/to/export \
  --repo tofu/tailscale/policy.hujson
```

If it fails: open a **reconcile** PR that brings the repo to live (especially
Haven tags and `tcp:11434` / `tcp:11436`). Review device tags vs `tagOwners`.
**Do not apply** until diff is clean (or Samuel signed off intentional drops).

---

## 3. First zero-diff plan

On the gateway, with **read-only** credentials only:

1. Confirm `tofu/tailscale` resource has **no** `overwrite_existing_content = true`.
2. Import ACL if state empty (`import` blocks or `tofu import tailscale_acl.policy acl`).
3. `platform-tofu` / `tofu plan` for `tofu/tailscale` must show **no ACL content change**.
4. Record the plan output in the step issue.

If the plan would rewrite Haven or other live-only grants: **stop**, go back to §2.

---

## 4. Enrol write path (YubiKeys)

1. Create write OAuth client in admin console (scopes: `policy_file` + required
   `devices:posture_attributes` + `devices:core:read` per trust-credentials docs).
2. On workstation: encrypt `client_id` / `client_secret` into
   `secrets/tailscale/write-oauth.sops.yaml` (YubiKey recipients only).
3. PR the ciphertext; CI `check-sops-yubikey-only` must pass.
4. Revoke every other policy-capable API key / OAuth client (§ design 3.2).
5. Enable **Prevent edits in the admin console** + external reference to this
   repo ([Tailscale GitOps docs](https://tailscale.com/docs/integrations/github/gitops)).
6. Confirm IdP MFA is YubiKey / passkey with no SMS/app fallback.

---

## 5. First guarded apply

Default path (gateway apply, token from workstation):

```bash
# Workstation (YubiKey touch):
TOKEN=$(scripts/tailscale/mint-apply-token --sops secrets/tailscale/write-oauth.sops.yaml)
# Save plan on gateway at known commit; copy plan file to workstation if signing:
scripts/tailscale/sign-plan --plan /path/to/tfplan --commit <sha> \
  --key ~/.ssh/arc-keychain-yk --out /path/to/tfplan.sig

# Gateway (token via SSH stdin or root-only env; never log it):
export TAILSCALE_API_KEY=…   # one-hour token only
export ARCFORGE_TAILSCALE_REQUIRE_PLAN_SIG=1
scripts/tailscale/apply-guarded --commit <sha> --plan /path/to/tfplan \
  --signature /path/to/tfplan.sig
# After Samuel's go, the wrapper will be allowed to invoke platform-tofu apply.
unset TAILSCALE_API_KEY
```

Alternative (Samuel decision): run apply on the workstation with the decrypted
secret never leaving that session; still shred afterwards.

---

## 6. Verify

- [ ] Haven SSH `tcp:2222` from operators still works.
- [ ] Gateway ↔ model ports `11434` / `11436` as live requires.
- [ ] Monitoring reaches agreed ports; customers still cannot reach each other.
- [ ] `scripts/tailscale/drift-check --repo … --alert-email samuel@arcforge.au` is green.
- [ ] Policy HuJSON `tests` + `test-policy.py` / expectation suite pass.

---

## 7. Rollback

1. Check out previous good `policy.hujson` commit.
2. Repeat guarded apply (§5) for that version.
3. Confirm drift-check green.
4. Console **Edit anyway** only as break-glass (IdP YubiKey); open `break-glass`
   issue; PR within 24h ([tracking.md](tracking.md)).

---

## 8. Retire the second home

1. Stop infrastructure `tf.sh` for Tailscale.
2. Delete infrastructure `terraform/tailscale` / duplicate policy paths (separate
   PR in that repo; this agent may lack access).
3. Shred workstation local state; revoke Bitwarden `terraform-oauth` / similar.
4. Remove any `apply/tailscale.env` write client secret from the gateway.

---

## 9. Headscale exit checklist

- [ ] Confirm no clients still use `headscale.rodda.xyz`.
- [ ] Do not reintroduce Headscale as ACL/control plane.
- [ ] Remove Headscale DNS when `rodda.xyz` migration allows (zone is lapsing).

---

## 10. Tailnet Lock (when Samuel enables it)

- [ ] ≥2 signing nodes (workstation + second device; not gateway/agent).
- [ ] Print disablement secrets; store offline with break-glass (not BWS).
- [ ] Enrolment: prefer `tailscale lock sign <nodekey>`; if using signed auth
      keys, accept Tailscale’s warning and never store them in BWS.
