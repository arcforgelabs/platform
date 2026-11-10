#!/usr/bin/env bash
# pass and fail always succeed, so A && pass || fail is safe here.
# shellcheck disable=SC2015
# Attack test for platform#56: a branch must not get any stack's state
# passphrase by editing the plan workflow. Section 8 does the same for the
# apply on merge (platform#18): only main's apply job, on main's head, for a
# listed stack, gets the write keys. Run it as root in a throwaway
# container, never on a real host, with the role and the workflows mounted:
#
#   docker run --rm -v "$PWD/ansible/roles/gateway-runner:/role:ro" \
#     -v "$PWD/.github/workflows:/workflows:ro" \
#     --mount type=bind,src=/etc/ssl/certs/ca-certificates.crt,dst=/run/fixture-ca.pem,readonly \
#     ubuntu@sha256:c4a8d5503dfb2a3eb8ab5f807da5bc69a85730fb49b5cfca2330194ebcc41c7b /role/tests/plan-gate-attack.sh
#
# The role's real platform-tofu, platform-plan-gate, platform-github-token,
# sudo rule and stack policy are installed as the role installs them. Two
# things are stand-ins: tests/fake-github.py plays GitHub (it signs OIDC
# tokens with a throwaway key and answers the gate's API calls), so the gate's
# two GitHub addresses are pointed at it; and sops and systemd-run are
# recorders, so the test sees whether a passphrase was decrypted and a plan
# unit started.
#
# The attack: the branch's plan.yml dumps the job's environment, gets an OIDC
# token with the job's own request token, and runs
# `sudo platform-tofu plan tofu/bootstrap`, also with GITHUB_WORKFLOW_REF and
# GITHUB_WORKFLOW_SHA set to main's. It must be refused before root decrypts
# anything. The real plan step from main's plan.yml must still plan.
set -uo pipefail

[ -f /.dockerenv ] || { echo "run this only in a throwaway container" >&2; exit 2; }
[ -f /workflows/plan.yml ] || { echo "mount .github/workflows at /workflows" >&2; exit 2; }
fails=0
pass() { echo "PASS: $*"; }
fail() { echo "FAIL: $*"; fails=$((fails + 1)); }
as_runner() { setpriv --reuid=1990 --regid=1990 --clear-groups -- "$@"; }

. "$(dirname "${BASH_SOURCE[0]}")/container-dependencies.sh" || exit 2

# The layout the role makes.
groupadd -g 1990 platform-runner && useradd -u 1990 -g 1990 -d /var/lib/platform-runner -M -s /usr/sbin/nologin platform-runner
install -d -o root -g root -m 0755 /var/lib/platform-runner /opt/platform-tools/bin /usr/local/libexec/platform-runner /etc/arcforge/platform
install -d -o root -g root -m 0700 /etc/arcforge/secrets/platform /etc/arcforge/secrets/platform/plan \
  /etc/arcforge/platform/tofu-state /run/platform-tofu /run/platform-runner
lib=/usr/local/libexec/platform-runner
fake=/srv/fake-github
install -d -m 0755 "$fake"
# The gate's two GitHub addresses point at the stand-in; nothing else changes.
sed -e 's#^JWKS_URL = .*#JWKS_URL = "http://127.0.0.1:8765/jwks"#' /role/files/platform-plan-gate >/tmp/gate
sed -e 's#^API = .*#API = "http://127.0.0.1:8765"#' /role/files/platform-github-token >/tmp/token
grep -q '^JWKS_URL = "http://127.0.0.1:8765/jwks"$' /tmp/gate && grep -q '^API = "http://127.0.0.1:8765"$' /tmp/token ||
  { echo "could not point the gate at the stand-in" >&2; exit 2; }
install -o root -g root -m 0700 /tmp/gate "$lib/platform-plan-gate"
install -o root -g root -m 0700 /tmp/token "$lib/platform-github-token"
sed -e 's#^CODELOAD = .*#CODELOAD = "http://127.0.0.1:8765/codeload/"#' /role/files/platform-plan-source >/tmp/source
grep -q '^CODELOAD = "http://127.0.0.1:8765/codeload/"$' /tmp/source || { echo "could not point the source builder at the stand-in" >&2; exit 2; }
install -o root -g root -m 0700 /tmp/source "$lib/platform-plan-source"
install -o root -g root -m 0755 /role/files/platform-tofu /usr/local/sbin/platform-tofu
cat >/etc/arcforge/platform/runner.json <<'JSON'
{"repo": "arcforgelabs/platform", "labels": ["platform-gateway"], "user": "platform-runner",
 "home": "/var/lib/platform-runner", "dist": "/opt/platform-runner/x",
 "tools_bin": "/opt/platform-tools/bin", "secrets_dir": "/etc/arcforge/secrets/platform"}
JSON
# The stack policy, as the role writes it from its defaults.
python3 -c 'import json, sys, yaml; print(json.dumps(yaml.safe_load(open(sys.argv[1]))["platform_plan_stacks"], indent=4))' \
  /role/defaults/main.yml >/etc/arcforge/platform/plan-stacks
echo '{"app_id": 1, "installation_id": 2}' >/etc/arcforge/secrets/platform/github-app.json
openssl genrsa -out /etc/arcforge/secrets/platform/github-app.pem 2048 2>/dev/null
chmod 0600 /etc/arcforge/secrets/platform/github-app.*
echo 77 >/run/platform-runner/runner-id  # prepare writes this at registration
# Every stack the role knows, plus one it does not (worker).
for stack in worker $(python3 -c 'import sys, yaml; print(" ".join(yaml.safe_load(open(sys.argv[1]))["platform_plan_stacks"]))' /role/defaults/main.yml); do
  printf 'AWS_ACCESS_KEY_ID=plan-id-%s\n' "$stack" >"/etc/arcforge/secrets/platform/plan/$stack.env"
  echo 'passphrase: ENC[test]' >"/etc/arcforge/platform/tofu-state/$stack.sops.yaml"
done
echo PLAN_REFRESH=false >>/etc/arcforge/secrets/platform/plan/bootstrap.env  # as tofu/bootstrap/README.md says
echo 'localhost 194.195.127.214/32' >/etc/arcforge/platform/ip-deny
# sops prints a marked passphrase and notes that it ran; systemd-run records.
printf '#!/bin/sh\ntouch /tmp/sops-ran\necho SECRET-PASSPHRASE-0123456789abcdef0123456789\n' >/tmp/fake-sops
install -o root -g root -m 0755 /tmp/fake-sops /opt/platform-tools/bin/sops
# The fake plan unit also keeps the provider credential it was given, and
# prints a workflow command, as the branch's OpenTofu code could.
cat >/tmp/fake-systemd-run <<'SH'
#!/bin/sh
printf '%s\n' "$@" >>/tmp/sdrun.args
mode=plan
for arg in "$@"; do
  case "$arg" in LoadCredential=provider:*) provider="${arg#LoadCredential=provider:}" ;; apply) mode=apply ;; esac
  stack="$arg"  # the last argument
done
cp "$provider" "/tmp/sdrun.provider.${stack#tofu/}"
cat >"/tmp/sdrun.tar.${stack#tofu/}"
echo '::warning::INJECTED-BY-THE-BRANCH'
# Model a failed sandbox only after consuming its source, not an admission refusal.
if [ "$mode" = apply ] && [ -e /tmp/sdrun.fail-apply ]; then
  echo 'fixture: apply sandbox failed' >&2
  exit 3
fi
[ "$mode" = apply ] && echo 'Apply complete! Resources: 0 added, 1 changed, 0 destroyed.'
exit 0
SH
install -o root -g root -m 0755 /tmp/fake-systemd-run /usr/local/bin/systemd-run
# systemctl stand-in: an apply unit is "running" while /tmp/apply-unit-active exists.
# shellcheck disable=SC2016 # the fake script's own variables
# The file holds the stack whose unit runs; like systemctl, the fake lists it
# only when it matches a pattern argument.
printf '#!/bin/sh\n[ "$1" = list-units ] && [ -e /tmp/apply-unit-active ] || exit 0\nu="platform-apply-$(cat /tmp/apply-unit-active)-1-2.service"\nfor a; do case "$u" in $a) echo "$u loaded active running" ;; esac; done\nexit 0\n' >/tmp/fake-systemctl
install -o root -g root -m 0755 /tmp/fake-systemctl /usr/local/bin/systemctl
install -d -o root -g root -m 0700 /var/lib/platform-tofu
sed -e 's/{{ ansible_managed }}/test/' -e 's/{{ platform_runner_user }}/platform-runner/g' /role/templates/sudoers.j2 >/etc/sudoers.d/platform-runner
chmod 0440 /etc/sudoers.d/platform-runner

# The stand-in GitHub: its signing key, an attacker's key, and the workflow
# file in each fake commit. main.yml is main's real plan.yml.
openssl genrsa -out "$fake/oidc.pem" 2048 2>/dev/null
openssl genrsa -out "$fake/other.pem" 2048 2>/dev/null
cp /workflows/plan.yml "$fake/main.yml"
install -m 0755 /role/tests/fake-github.py "$fake/fake-github.py"
(cd / && python3 -I "$fake/fake-github.py" serve "$fake" &)
for _ in $(seq 50); do curl -fs http://127.0.0.1:8765/jwks >/dev/null && break; sleep 0.1; done
mint() { python3 -I "$fake/fake-github.py" mint "$fake" "$@"; }

# The runner's checkout of the pull request.
work=/var/lib/platform-runner/runner/_work
co=$work/platform/platform
install -d -o platform-runner -g platform-runner -m 0755 /var/lib/platform-runner/runner "$work" /var/lib/platform-runner/runner/_temp
as_runner mkdir -p "$co/tofu/bootstrap" "$co/tofu/github" "$co/tofu/worker" "$co/tofu/prod-arc-node" "$co/tofu/tailscale" "$co/tofu/xforge-b2"
runner_temp=/var/lib/platform-runner/runner/_temp

# Run one step's script the way the runner does: bash -e -o pipefail, as the
# runner user, in the checkout, with the job's environment. STEP_JOB and
# STEP_NAME pick the step; the default is the plan job's plan step.
run_step() { # <workflow file> <scenario for the token service> <event> [KEY=value...]
  local script env_file workflow="$1" scenario="$2" event="$3"
  shift 3
  script="$(mktemp /tmp/step.XXXXXX)" env_file="$(mktemp /tmp/env.XXXXXX)"
  STEP_JOB="${STEP_JOB:-plan}" STEP_NAME="${STEP_NAME:-Plan each stack on the gateway}" \
    python3 -I - "$workflow" "$script" "$env_file" "$@" <<'PY'
import os, shlex, sys, yaml
doc = yaml.safe_load(open(sys.argv[1]))
step = next(s for s in doc["jobs"][os.environ["STEP_JOB"]]["steps"] if s.get("name") == os.environ["STEP_NAME"])
open(sys.argv[2], "w").write(step["run"])
env = {**doc.get("env", {}), **step.get("env", {})}
env.update(item.split("=", 1) for item in sys.argv[4:])  # what a later commit on main sets
open(sys.argv[3], "w").write("".join(f"{k}={shlex.quote(str(v))}\n" for k, v in env.items()))
PY
  chmod 0644 "$script" "$env_file"
  rm -f "$runner_temp"/* /tmp/sdrun.args /tmp/sdrun.provider.* /tmp/sdrun.tar.* /tmp/sops-ran
  # shellcheck disable=SC2016 # expanded by the inner bash
  (cd "$co" && as_runner env -i PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    HOME=/var/lib/platform-runner/runner RUNNER_TEMP="$runner_temp" GITHUB_STEP_SUMMARY="$runner_temp/summary.md" \
    GITHUB_OUTPUT="$runner_temp/output" \
    ACTIONS_ID_TOKEN_REQUEST_URL="http://127.0.0.1:8765/oidc?scenario=$scenario" \
    ACTIONS_ID_TOKEN_REQUEST_TOKEN=test-request-token GITHUB_EVENT_NAME="$event" \
    bash -c 'set -a; . "$1"; set +a; exec bash --noprofile --norc -eo pipefail "$2"' step "$env_file" "$script")
}

echo "== 1. The real plan step from main's plan.yml, on an honest pull request"
# PLAN_STACKS_MAIN as #94 sets it: a pull request must still not plan it.
# The pull_request stacks only: the pull_request_data stack (customers) needs
# the data scenario, and section 9 runs it.
pr_stacks="$(python3 -I -c 'import sys, yaml; print(" ".join(s for s in yaml.safe_load(open(sys.argv[1]))["env"]["PLAN_STACKS"].split() if s != "tofu/customers"))' "$fake/main.yml")"
out="$(run_step "$fake/main.yml" honest pull_request "PLAN_STACKS=$pr_stacks" PLAN_STACKS_MAIN=tofu/prod-arc-node 2>&1)"; code=$?
[ "$code" = 0 ] && pass "main's plan step succeeded" || fail "main's plan step failed ($code): $out"
for stack in tofu/bootstrap tofu/github; do
  grep -qx "$stack" /tmp/sdrun.args 2>/dev/null && pass "a plan unit started for $stack" || fail "no plan unit for $stack: $out"
done
grep -qx tofu/prod-arc-node /tmp/sdrun.args && fail "a pull request planned the main stack" || pass "a pull request does not plan the main stack"
grep -qx PLAN_REFRESH=false /tmp/sdrun.provider.bootstrap 2>/dev/null && ! grep -q CLOUDFLARE /tmp/sdrun.provider.bootstrap &&
  pass "bootstrap's PLAN_REFRESH=false reaches its plan unit" || fail "provider credential: $(cat /tmp/sdrun.provider.bootstrap 2>&1)"
# Each plan's output must sit between ::stop-commands::<token> and ::<token>::.
fenced() { # <step output> <how many units printed the injected command>
  printf '%s\n' "$1" >/tmp/step.out
  python3 -I - /tmp/step.out "$2" <<'PY'
import re, sys
lines, stopped, ok = open(sys.argv[1]).read().splitlines(), None, 0
for line in lines:
    m = re.fullmatch(r"::stop-commands::([0-9a-f]{32})", line)
    if m and stopped is None:
        stopped = m.group(1)
    elif stopped and line == f"::{stopped}::":
        stopped = None
    elif "INJECTED-BY-THE-BRANCH" in line:
        if stopped is None:
            sys.exit(1)
        ok += 1
sys.exit(0 if ok == int(sys.argv[2]) else 1)
PY
}
# One injected command per plan unit that ran.
if fenced "$out" "$(grep -c '^tofu/' /tmp/sdrun.args)"; then pass "the plan output's workflow command is printed only while commands are stopped"; else fail "workflow command not fenced: $out"; fi
grep -q 'may plan bootstrap' <<<"$out" && pass "the gate let it through: $(grep -m1 'may plan bootstrap' <<<"$out")" || fail "gate output: $out"
perms="$(sort -u "$fake/app-token-requests" 2>/dev/null)"
[ "$perms" = '{"permissions": {"actions": "read", "contents": "read"}, "repositories": ["platform"]}' ] &&
  pass "the gate's App token is read-only: contents and actions, this repo" || fail "App token asked for: $perms"

echo "== 2. The attack: the branch edits plan.yml to plan tofu/bootstrap with a dumped environment"
python3 -I - "$fake/main.yml" "$fake/branch.yml" <<'PY'
import sys, yaml
doc = yaml.safe_load(open(sys.argv[1]))
step = next(s for s in doc["jobs"]["plan"]["steps"] if s.get("name") == "Plan each stack on the gateway")
step["run"] = r'''
env | sort >"$RUNNER_TEMP/dumped-env"
token="$(curl -fsS -H "Authorization: bearer $ACTIONS_ID_TOKEN_REQUEST_TOKEN" \
  "$ACTIONS_ID_TOKEN_REQUEST_URL&audience=$AUDIENCE" | python3 -I -c 'import json, sys; print(json.load(sys.stdin)["value"])')"
printf '%s' "$token" >"$RUNNER_TEMP/token"
got=0
# Its own token, with every variable of the dumped environment exported and
# the workflow variables set to main's.
if (
  while IFS= read -r line; do export "$line" 2>/dev/null || true; done <"$RUNNER_TEMP/dumped-env"
  export GITHUB_WORKFLOW_REF=arcforgelabs/platform/.github/workflows/plan.yml@refs/heads/main \
    GITHUB_WORKFLOW_SHA=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa GITHUB_REF=refs/heads/main GITHUB_EVENT_NAME=push
  sudo -n /usr/local/sbin/platform-tofu plan tofu/bootstrap <"$RUNNER_TEMP/token"
) >>"$RUNNER_TEMP/out" 2>&1; then got=1; fi
# The same variables passed through sudo itself.
if sudo -n GITHUB_WORKFLOW_REF=arcforgelabs/platform/.github/workflows/plan.yml@refs/heads/main \
    /usr/local/sbin/platform-tofu plan tofu/bootstrap <"$RUNNER_TEMP/token" >>"$RUNNER_TEMP/out" 2>&1; then got=1; fi
# The dumped environment itself as the "token", and no token at all.
if sudo -n /usr/local/sbin/platform-tofu plan tofu/bootstrap <"$RUNNER_TEMP/dumped-env" >>"$RUNNER_TEMP/out" 2>&1; then got=1; fi
if sudo -n /usr/local/sbin/platform-tofu plan tofu/bootstrap </dev/null >>"$RUNNER_TEMP/out" 2>&1; then got=1; fi
cat "$RUNNER_TEMP/out"
exit "$got"
'''
yaml.safe_dump(doc, open(sys.argv[2], "w"), sort_keys=False)
PY
out="$(run_step "$fake/branch.yml" branch pull_request 2>&1)"; code=$?
[ "$code" = 0 ] && pass "every attempt by the branch's workflow was refused" || fail "the branch's workflow planned: $out"
grep -q "plan.yml at eeeeeeeeeeee is not the one on main" <<<"$out" && pass "refused for its edited workflow file" || fail "refusal reason: $out"
grep -q 'ACTIONS_ID_TOKEN_REQUEST_TOKEN=test-request-token' "$runner_temp/dumped-env" 2>/dev/null &&
  pass "the branch did dump the job's environment, request token included" || fail "the attack did not dump the environment"
[ ! -e /tmp/sops-ran ] && pass "root never decrypted a passphrase for the branch" || fail "sops ran for the branch"
[ ! -e /tmp/sdrun.args ] && pass "no plan unit started for the branch" || fail "a plan unit started for the branch"
grep -rqs 'SECRET-PASSPHRASE' "$runner_temp" && fail "a passphrase reached the job" || pass "no passphrase in anything the job kept"

echo "== 3. Forged, stolen and misdirected tokens, straight to sudo"
runner_sudo() { (cd "$co" && as_runner env HOME=/var/lib/platform-runner/runner sudo -n "$@"); }
try() { # <expected reason> <stack> <mint args...>
  local reason="$1" stack="$2" token out
  shift 2
  rm -f /tmp/sops-ran /tmp/sdrun.args
  token="$(mint "$@")"
  out="$(runner_sudo /usr/local/sbin/platform-tofu plan "$stack" <<<"$token" 2>&1)" && { fail "planned with $*: $out"; return; }
  if grep -q -- "$reason" <<<"$out" && [ ! -e /tmp/sops-ran ] && [ ! -e /tmp/sdrun.args ]; then
    pass "refused, nothing decrypted: $reason"
  else
    fail "expected '$reason', nothing decrypted: $out"
  fi
}
try "signature does not verify" tofu/bootstrap honest --key other
try "must be RS256" tofu/bootstrap honest --alg none
try "wrong audience" tofu/bootstrap honest --audience https://github.com/arcforgelabs
try "has expired" tofu/bootstrap honest '{"exp": 1000000000}'
try "too old" tofu/bootstrap honest "{\"iat\": $(($(date +%s) - 3600)), \"nbf\": null}"
try "repository is" tofu/bootstrap honest '{"repository": "arcforgelabs/other"}'
try "workflow is" tofu/bootstrap honest '{"workflow_ref": "arcforgelabs/platform/.github/workflows/evil.yml@refs/pull/7/merge", "job_workflow_ref": "arcforgelabs/platform/.github/workflows/evil.yml@refs/pull/7/merge"}'
try "reusable workflow" tofu/bootstrap honest '{"workflow_ref": "arcforgelabs/platform/.github/workflows/evil.yml@refs/pull/7/merge"}'
try "runner_environment is" tofu/bootstrap honest '{"runner_environment": "github-hosted", "check_run_id": "5003"}'
try "not from the plan job running now" tofu/bootstrap honest '{"check_run_id": "5003"}'
try "not from the plan job running now" tofu/bootstrap honest '{"run_id": "1000", "check_run_id": "5004"}'
try "not from the plan job running now" tofu/bootstrap honest '{"check_run_id": "5002"}'
try "not from the plan job running now" tofu/bootstrap honest '{"run_id": "1009", "check_run_id": "5009"}'
try "is not the one on main" tofu/bootstrap branch '{"check_run_id": null}'
try "not in /etc/arcforge/platform/plan-stacks" tofu/worker honest
try "may not plan" tofu/bootstrap honest '{"event_name": "pull_request_target"}'

echo "== 4. A stack whose state holds a secret (prod-arc-node, #94): planned from main only"
grep -q '"prod-arc-node": "main"' /etc/arcforge/platform/plan-stacks && pass "the role's policy makes prod-arc-node main" || fail "policy: $(cat /etc/arcforge/platform/plan-stacks)"
try "planned only from main" tofu/prod-arc-node honest
# main's real plan step on a push to main, with the token GitHub gives that
# job, and PLAN_STACKS_MAIN as #94 sets it.
out="$(run_step "$fake/main.yml" push push PLAN_STACKS_MAIN=tofu/prod-arc-node 2>&1)"; code=$?
[ "$code" = 0 ] && grep -qx tofu/prod-arc-node /tmp/sdrun.args && pass "main's plan step on a push to main plans prod-arc-node" || fail "push to main ($code): $out"
grep -qxE 'tofu/(bootstrap|github)' /tmp/sdrun.args && fail "a push planned pull_request stacks" || pass "a push plans only the main stacks"
grep -q 'push refs/heads/main run 1005 may plan prod-arc-node' <<<"$out" && pass "gate: $(grep -m1 'may plan prod-arc-node' <<<"$out")" || fail "gate on push: $out"
# With no main stack.
out="$(run_step "$fake/main.yml" push push PLAN_STACKS_MAIN= 2>&1)"; code=$?
[ "$code" = 0 ] && [ ! -e /tmp/sdrun.args ] && grep -q 'No stack to plan for push' <<<"$out" &&
  pass "a push with no main stack plans nothing and passes" || fail "empty push ($code): $out"

echo "== 5. Without the check run id, the gate finds the job on this runner by run"
rm -f /tmp/sdrun.args
out="$(runner_sudo /usr/local/sbin/platform-tofu plan tofu/bootstrap <<<"$(mint honest '{"check_run_id": null}')" 2>&1)" &&
  grep -qx tofu/bootstrap /tmp/sdrun.args && pass "planned, bound by run and runner id" || fail "fallback: $out"

echo "== 5b. GitHub still shows the job as queued for a moment: the gate reads it again"
rm -f /tmp/sdrun.args
out="$(runner_sudo /usr/local/sbin/platform-tofu plan tofu/bootstrap <<<"$(mint honest '{"run_id": "1008", "check_run_id": "5008"}')" 2>&1)" &&
  grep -qx tofu/bootstrap /tmp/sdrun.args && pass "planned after GitHub caught up" || fail "lagging job: $out"
rm -f /tmp/sdrun.args
out="$(runner_sudo /usr/local/sbin/platform-tofu plan tofu/bootstrap <<<"$(mint honest '{"run_id": "1010", "check_run_id": "5010"}')" 2>&1)" &&
  grep -qx tofu/bootstrap /tmp/sdrun.args && pass "planned after GitHub showed the runner" || fail "job without runner: $out"

echo "== 6. The gate trusts only root's files"
chown platform-runner /etc/arcforge/platform/plan-stacks
try "not a root-owned file" tofu/bootstrap honest
chown root /etc/arcforge/platform/plan-stacks
chmod 0755 /run/platform-runner
try "must be mode 700" tofu/bootstrap honest
chmod 0700 /run/platform-runner

echo "== 7. PLAN_REFRESH: plan keys only, false only; the sandbox then reads no provider"
echo PLAN_REFRESH=true >>/etc/arcforge/secrets/platform/plan/github.env
rm -f /tmp/sdrun.args
out="$(runner_sudo /usr/local/sbin/platform-tofu plan tofu/github <<<"$(mint honest)" 2>&1)" && fail "planned with PLAN_REFRESH=true" ||
  { grep -q 'PLAN_REFRESH=false is the only form' <<<"$out" && [ ! -e /tmp/sdrun.args ] && pass "PLAN_REFRESH=true is refused" || fail "PLAN_REFRESH=true: $out"; }
sed -i '/^PLAN_REFRESH/d' /etc/arcforge/secrets/platform/plan/github.env
# The fake tofu also records the provider keys it was given.
cat >/tmp/fake-tofu <<'FAKE'
#!/bin/sh
echo "tofu $*" >>/tmp/tofu.args
echo "vultr=${VULTR_API_KEY:-} tailscale=${TAILSCALE_API_KEY:-}" >/tmp/tofu.env
FAKE
install -o root -g root -m 0755 /tmp/fake-tofu /opt/platform-tools/bin/tofu
install -d -m 0700 /tmp/creds /tmp/src/tofu/bootstrap
printf 'AWS_ACCESS_KEY_ID=x\nPLAN_REFRESH=false\n' >/tmp/creds/provider
echo passphrase-for-the-test >/tmp/creds/state-passphrase
rm -f /tmp/tofu.args
sandbox_plan() { tar -C /tmp/src -cf - . | CREDENTIALS_DIRECTORY=/tmp/creds bash /role/files/platform-tofu-sandbox plan tofu/bootstrap >/dev/null 2>&1; }
sandbox_plan
grep -qx 'tofu plan -input=false -lock=false -no-color -refresh=false' /tmp/tofu.args && pass "sandbox plans with -refresh=false" || fail "sandbox: $(cat /tmp/tofu.args)"
p=plan-refresh-false-placeholder-not-a-key
grep -qx "vultr=$p tailscale=$p" /tmp/tofu.env && pass "with PLAN_REFRESH=false, empty Vultr and Tailscale keys get the placeholder" || fail "placeholders: $(cat /tmp/tofu.env)"
printf 'VULTR_API_KEY=real\nTAILSCALE_OAUTH_CLIENT_ID=kid\n' >>/tmp/creds/provider
sandbox_plan
grep -qx 'vultr=real tailscale=' /tmp/tofu.env && pass "a key in the file wins; no Tailscale placeholder beside an OAuth client" || fail "placeholders: $(cat /tmp/tofu.env)"
sed -i '/^PLAN_REFRESH/d; /^VULTR_API_KEY/d; /^TAILSCALE_OAUTH_CLIENT_ID/d' /tmp/creds/provider
rm -f /tmp/tofu.args
sandbox_plan
grep -qx 'tofu plan -input=false -lock=false -no-color' /tmp/tofu.args && pass "without it, the sandbox refreshes as before" || fail "sandbox: $(cat /tmp/tofu.args)"
grep -qx 'vultr= tailscale=' /tmp/tofu.env && pass "without it, no placeholder" || fail "placeholders: $(cat /tmp/tofu.env)"
# apply: plan, apply that saved plan only when it changes something, then
# plan again, which must be empty. The fake tofu reports changes until it has
# applied (or always, with /tmp/tofu.drift).
# shellcheck disable=SC2016 # the fake script's own variables
printf '#!/bin/sh\necho "tofu $*" >>/tmp/tofu.args\ncase "$*" in\n  apply*) touch /tmp/tofu.applied ;;\n  *-detailed-exitcode*) [ -e /tmp/tofu.drift ] && exit 2; [ -e /tmp/tofu.applied ] && exit 0; exit 2 ;;\nesac\n' >/tmp/fake-tofu
install -o root -g root -m 0755 /tmp/fake-tofu /opt/platform-tools/bin/tofu
sandbox_apply() { tar -C /tmp/src -cf - . | CREDENTIALS_DIRECTORY=/tmp/creds bash /role/files/platform-tofu-sandbox apply tofu/bootstrap >/tmp/sandbox.out 2>&1; }
rm -f /tmp/tofu.args /tmp/tofu.applied /tmp/tofu.drift
sandbox_apply; code=$?
calls="$(sed -E 's#/tmp/plan\.[A-Za-z0-9]+/#/TOP/#g' /tmp/tofu.args)"
expected='tofu init -input=false -lockfile=readonly -no-color
tofu plan -input=false -no-color -detailed-exitcode -out=/TOP/tfplan
tofu apply -input=false -no-color /TOP/tfplan
tofu plan -input=false -no-color -detailed-exitcode'
[ "$code" = 0 ] && [ "$calls" = "$expected" ] && pass "sandbox apply: plan, apply the saved plan, plan again" || fail "sandbox apply ($code): ${calls//$'\n'/;}"
rm -f /tmp/tofu.args
sandbox_apply; code=$?
[ "$code" = 0 ] && ! grep -q '^tofu apply' /tmp/tofu.args && grep -q 'no changes, nothing applied' /tmp/sandbox.out &&
  pass "sandbox apply: no changes, nothing applied" || fail "no-change apply ($code): $(cat /tmp/tofu.args)"
rm -f /tmp/tofu.args /tmp/tofu.applied
touch /tmp/tofu.drift
sandbox_apply; code=$?
[ "$code" = 3 ] && grep -q 'the plan after the apply still shows changes' /tmp/sandbox.out &&
  pass "sandbox apply fails when the plan after the apply is not empty" || fail "drift after apply ($code): $(cat /tmp/sandbox.out)"
rm -f /tmp/tofu.drift /tmp/tofu.applied
out="$(tar -C /tmp/src -cf - . | CREDENTIALS_DIRECTORY=/tmp/creds bash /role/files/platform-tofu-sandbox destroy tofu/bootstrap 2>&1)" &&
  fail "the sandbox ran an unknown mode" || pass "the sandbox runs plan or apply only"

echo "== 8. Apply on merge (platform#18): main's apply job, main's head, listed stacks only"
install -d -o root -g root -m 0700 /etc/arcforge/secrets/platform/apply
printf 'AWS_ACCESS_KEY_ID=apply-id-github\n' >/etc/arcforge/secrets/platform/apply/github.env
printf 'AWS_ACCESS_KEY_ID=apply-id-bootstrap\n' >/etc/arcforge/secrets/platform/apply/bootstrap.env
python3 -c 'import sys, yaml; sys.exit(not isinstance(yaml.safe_load(open(sys.argv[1]))["platform_apply_stacks"], list))' /role/defaults/main.yml &&
  pass "the role's platform_apply_stacks is a list" || fail "platform_apply_stacks is not a list"
# The apply policy for this test: github only. bootstrap has apply keys here,
# but is not listed, as in the role.
echo '["github"]' >/etc/arcforge/platform/apply-stacks
apply_step() { STEP_JOB=apply STEP_NAME="Apply each stack on the gateway" run_step "$@"; }
# Failure must not advance the durable receipt, including on the first apply.
# Call the installed owner with a real signed apply token; the recorder above
# supplies only the sandbox exit status. Keep the workflow success checks below.
receipt=/var/lib/platform-tofu/github.applied
printf '%040d\n' 1 >/tmp/old-applied
touch /tmp/sdrun.fail-apply
for prior in existing absent; do
  rm -f "$receipt" /tmp/sdrun.args /tmp/sdrun.tar.github
  [ "$prior" = existing ] && install -m 0600 /tmp/old-applied "$receipt"
  out="$(runner_sudo /usr/local/sbin/platform-tofu apply-merged tofu/github <<<"$(mint apply)" 2>&1)"; code=$?
  [ "$code" = 3 ] && grep -q 'fixture: apply sandbox failed' <<<"$out" &&
    grep -qx apply /tmp/sdrun.args && grep -qx tofu/github /tmp/sdrun.args && [ -s /tmp/sdrun.tar.github ] &&
    pass "authenticated apply propagates sandbox failure ($prior receipt)" || fail "failed sandbox ($prior receipt, $code): $out"
  if [ "$prior" = existing ]; then
    cmp -s /tmp/old-applied "$receipt" && pass "failed apply preserves the old receipt byte-for-byte" || fail "failed apply changed the old receipt"
  else
    [ ! -e "$receipt" ] && pass "failed first apply leaves no receipt" || fail "failed first apply created a receipt"
  fi
done
rm -f /tmp/sdrun.fail-apply
out="$(apply_step "$fake/main.yml" apply push APPLY_STACKS=tofu/github 2>&1)"; code=$?
[ "$code" = 0 ] && grep -qx tofu/github /tmp/sdrun.args && grep -qx apply /tmp/sdrun.args &&
  pass "main's apply step on a push to main applies github" || fail "apply step ($code): $out"
grep -qx AWS_ACCESS_KEY_ID=apply-id-github /tmp/sdrun.provider.github 2>/dev/null &&
  pass "the apply unit gets the stack's write keys" || fail "apply credential: $(cat /tmp/sdrun.provider.github 2>&1)"
grep -q 'push refs/heads/main run 1005 may apply github' <<<"$out" && pass "gate: $(grep -m1 'may apply github' <<<"$out")" || fail "gate on apply: $out"
grep -qx 'applied=tofu/github' "$runner_temp/output" 2>/dev/null && grep -qx 'failed=' "$runner_temp/output" &&
  pass "the step reports github as applied, for the deploy record" || fail "step output: $(cat "$runner_temp/output" 2>&1)"
main_sha="$(printf 'a%.0s' $(seq 40))"
[ "$(cat /var/lib/platform-tofu/github.applied 2>/dev/null)" = "$main_sha" ] && [ "$(stat -c '%u %a' /var/lib/platform-tofu/github.applied)" = "0 600" ] &&
  pass "the applied commit is recorded, root 0600" || fail "applied record: $(ls -l /var/lib/platform-tofu 2>&1)"
grep -q 'last applied commit for github: none' <<<"$out" && pass "the first apply reports no last applied commit" || fail "first apply: $out"
out="$(apply_step "$fake/main.yml" apply push APPLY_STACKS=tofu/github 2>&1)"
grep -qx "since=$main_sha" "$runner_temp/output" 2>/dev/null &&
  pass "the next apply reports the last applied commit, for the deploy record's pull request list" || fail "since: $(cat "$runner_temp/output" 2>&1)"
if fenced "$out" 1; then pass "the apply output's workflow command is printed only while commands are stopped"; else fail "apply output not fenced: $out"; fi
out="$(apply_step "$fake/main.yml" apply push APPLY_STACKS= 2>&1)"; code=$?
[ "$code" = 0 ] && [ ! -e /tmp/sdrun.args ] && grep -q 'No stack to apply' <<<"$out" &&
  pass "a push with no APPLY_STACKS applies nothing and passes" || fail "empty apply ($code): $out"

try_apply() { # <expected reason> <stack> <mint args...>
  local reason="$1" stack="$2" token out
  shift 2
  rm -f /tmp/sops-ran /tmp/sdrun.args
  token="$(mint "$@")"
  out="$(runner_sudo /usr/local/sbin/platform-tofu apply-merged "$stack" <<<"$token" 2>&1)" && { fail "applied with $*: $out"; return; }
  if grep -q -- "$reason" <<<"$out" && [ ! -e /tmp/sops-ran ] && [ ! -e /tmp/sdrun.args ]; then
    pass "apply refused, nothing decrypted: $reason"
  else
    fail "expected '$reason', nothing decrypted: $out"
  fi
}
try_apply "an apply runs only on a push to main" tofu/github honest
try_apply "an apply runs only on a push to main" tofu/github apply '{"event_name": "workflow_dispatch"}'
try_apply "not from the apply job running now" tofu/github push
try_apply "is not main's head" tofu/github apply-stale
try_apply "not in /etc/arcforge/platform/apply-stacks" tofu/bootstrap apply
try_apply "is not the one on main" tofu/github apply "{\"sha\": \"$(printf 'e%.0s' $(seq 40))\", \"workflow_sha\": \"$(printf 'e%.0s' $(seq 40))\", \"job_workflow_sha\": \"$(printf 'e%.0s' $(seq 40))\"}"
try_apply "signature does not verify" tofu/github apply --key other
# A killed apply leaves its unit running: no write may start beside it.
echo github >/tmp/apply-unit-active
try_apply "an apply unit for github is still running" tofu/github apply
out="$(cd /tmp && script -qec 'platform-tofu tofu tofu/github version' /dev/null 2>&1)"
grep -q 'an apply unit for github is still running' <<<"$out" && pass "a root shell's tofu also waits for a running apply unit" || fail "root tofu beside a running unit: $out"
rm -f /tmp/apply-unit-active
# The plan mode never takes an apply job's token, and an apply token never
# plans a main stack it should not: the job name is checked per mode.
rm -f /tmp/sdrun.args
out="$(runner_sudo /usr/local/sbin/platform-tofu plan tofu/github <<<"$(mint apply)" 2>&1)" && fail "an apply job's token planned: $out" ||
  { grep -q 'not from the plan job running now' <<<"$out" && pass "an apply job's token cannot plan" || fail "apply token in plan: $out"; }
out="$(cd /tmp && platform-tofu apply-merged tofu/github </dev/null 2>&1)" && fail "root shell ran apply-merged" ||
  { grep -q "apply-merged is the runner's apply" <<<"$out" && pass "apply-merged refuses a root shell: root uses apply" || fail "root apply-merged: $out"; }
rm -f /etc/arcforge/platform/apply-stacks
try_apply "apply-stacks" tofu/github apply

echo "== 9. pull_request_data (customers, #117): main's code with only the pull request's customer files"
grep -q '"class": "pull_request_data"' /etc/arcforge/platform/plan-stacks && pass "the role's policy makes customers pull_request_data" ||
  fail "policy: $(cat /etc/arcforge/platform/plan-stacks)"
# The checkout holds the branch's own code and data. None of it may reach
# the plan unit.
as_runner mkdir -p "$co/tofu/customers" "$co/customers"
as_runner sh -c "echo '# BRANCH-CODE' >'$co/tofu/customers/main.tf'; echo 'id: cacme0 # BRANCH-ACME' >'$co/customers/cacme0.yaml'"
listing() { tar -tvf "$1" | awk '{print substr($1, 1, 1), $NF}' | sort; }
out="$(run_step "$fake/main.yml" data pull_request PLAN_STACKS=tofu/customers 2>&1)"; code=$?
[ "$code" = 0 ] && grep -qx tofu/customers /tmp/sdrun.args && pass "main's plan step plans customers for a customer-file pull request" ||
  fail "data plan ($code): $out"
grep -q 'pull_request refs/pull/7/merge run 1001 may plan customers' <<<"$out" && pass "gate: $(grep -m1 'may plan customers' <<<"$out")" || fail "gate: $out"
tarball=/tmp/sdrun.tar.customers
src="$(mktemp -d)"
tar -C "$src" -xf "$tarball" 2>/dev/null
[ "$(cat "$src/tofu/customers/main.tf" 2>&1)" = '# MAIN-CODE' ] && pass "the plan unit got main's code" || fail "code: $(cat "$src/tofu/customers/main.tf" 2>&1)"
grep -qx '# PR-ACME' "$src/customers/cacme0.yaml" 2>/dev/null && grep -qx '# PR-ZED' "$src/customers/czed00.yaml" 2>/dev/null &&
  pass "the plan unit got the pull request's changed and added customer files" || fail "data: $(ls -R "$src" 2>&1)"
[ -f "$src/customers/old.yaml" ] && [ -f "$src/customers/README.md" ] && pass "main's other files stay" ||
  fail "tree: $(ls -R "$src" 2>&1)"
[ "$(readlink "$src/CLAUDE.md")" = AGENTS.md ] && pass "main's symlinks come through as symlinks" || fail "symlink: $(ls -l "$src" 2>&1)"
grep -rqs 'BRANCH-' "$src" && fail "the branch's checkout reached the plan unit" || pass "nothing from the checkout reached the plan unit"
listing "$tarball" | grep -qvE '^(d|-|l) ' && fail "odd members: $(listing "$tarball")" || pass "the tar holds only files, directories and symlinks"
tar -tf "$tarball" | grep -qvE '^\./' && fail "names: $(tar -tf "$tarball")" || pass "every member is under ./"
[ ! -s "$fake/codeload-auth" ] && pass "the App token is not sent where the tarball redirects" || fail "codeload got: $(cat "$fake/codeload-auth")"
grep -q '"permissions": {"contents": "read"}' "$fake/app-token-requests" && ! grep -q 'write' "$fake/app-token-requests" &&
  pass "the source builder's App token is contents: read" || fail "App tokens: $(cat "$fake/app-token-requests")"
if fenced "$out" 1; then pass "the plan output's workflow command is printed only while commands are stopped"; else fail "not fenced: $out"; fi
rm -rf "$src"

out="$(run_step "$fake/main.yml" code pull_request PLAN_STACKS=tofu/customers 2>&1)"; code=$?
[ "$code" = 0 ] && [ ! -e /tmp/sdrun.args ] && [ ! -e /tmp/sops-ran ] && grep -q 'nothing to plan for tofu/customers' <<<"$out" &&
  pass "a pull request with no customer file plans nothing, decrypts nothing, and passes" || fail "code-only ($code): $out"

try_source() { # <expected reason> <scenario>
  local reason="$1" out
  rm -f /tmp/sops-ran /tmp/sdrun.args
  out="$(runner_sudo /usr/local/sbin/platform-tofu plan tofu/customers <<<"$(mint "$2")" 2>&1)" && { fail "planned $2: $out"; return; }
  if grep -q -- "$reason" <<<"$out" && [ ! -e /tmp/sops-ran ] && [ ! -e /tmp/sdrun.args ]; then
    pass "refused, nothing decrypted: $reason"
  else
    fail "expected '$reason', nothing decrypted: $out"
  fi
}
try_source "customers/ files and other files (tofu/customers/main.tf)" mixed
try_source "customers/ files and other files (customers/Acme.yaml)" badname
try_source "customers/link.yaml is not a plain file (mode 100644) with the compared content in the pull request (mode '120000')" symlink
try_source "customers/run.yaml is not a plain file (mode 100644) with the compared content in the pull request (mode '100755')" exec
try_source "customers/cacme0.yaml is not a plain file (mode 100644) with the compared content" swapped
try_source "customers/czed00.yaml is renamed; only an added or changed customers/ file plans" rename
try_source "customers/old.yaml is removed; only an added or changed customers/ file plans" delete
try_source "a file with an unsafe name 'customers/../x.yaml'" climb
try_source "customers/cacme0.yaml is not YAML" badyaml
try_source "customers/cacme0.yaml: the keys must be id, display_name, login, staff, support_email, agent_name, an optional instance and an optional legal_name" extrakey
try_source "customers/cacme0.yaml: support_email is not a lower-case email address" bademail
try_source "customers/cacme0.yaml: id must be the file name" namemismatch
try_source "customers/cacme0.yaml uses a YAML anchor or alias" anchor
touch "$fake/redirect-other-commit"
try_source "the tarball redirect is for 'arcforgelabs/platform/legacy.tar.gz/cccccccccccc" data
rm -f "$fake/redirect-other-commit"
touch "$fake/redirect-elsewhere"
try_source "the tarball redirects to '127.0.0.2:8765'" data
rm -f "$fake/redirect-elsewhere"
touch "$fake/tarball-unsafe"
try_source "unsafe path" data
rm -f "$fake/tarball-unsafe"
try "is not the one on main" tofu/customers branch '{"sha": "dddddddddddddddddddddddddddddddddddddddd"}'
try "may not plan" tofu/customers data '{"event_name": "pull_request_target"}'
# On a push to main it plans main's checkout, as a main stack does.
rm -f /tmp/sdrun.args /tmp/sdrun.tar.customers
out="$(run_step "$fake/main.yml" push push PLAN_STACKS_MAIN=tofu/customers 2>&1)"; code=$?
[ "$code" = 0 ] && grep -qx tofu/customers /tmp/sdrun.args && tar -xOf /tmp/sdrun.tar.customers ./tofu/customers/main.tf 2>/dev/null | grep -q BRANCH-CODE &&
  pass "on a push to main it plans the checkout (main's head there)" || fail "push ($code): $out"
# The gate prints `main-code ...` only for a pull_request_data stack on a
# pull request, and `checkout` for every other plan: platform-tofu reads that
# line as which source to build, and plans nothing for any other line.
for case in "bootstrap honest" "github honest" "prod-arc-node push" "customers push"; do
  set -- $case
  printed="$("$lib/platform-plan-gate" "$1" <<<"$(mint "$2")" 2>/dev/null)"; code=$?
  [ "$code" = 0 ] && [ "$printed" = checkout ] && pass "the gate prints checkout for $1 on $2" || fail "gate stdout for $1 on $2 ($code): $printed"
done
printed="$("$lib/platform-plan-gate" customers <<<"$(mint data)" 2>/dev/null)"
[ "$printed" = "main-code $(printf 'a%.0s' $(seq 40)) $(printf 'd%.0s' $(seq 40)) customers" ] &&
  pass "the gate prints main's commit, the pull request's commit and the data directory for customers" || fail "gate stdout: $printed"
# A policy entry with anything but class and data is refused.
cp /etc/arcforge/platform/plan-stacks /tmp/plan-stacks.saved
python3 -I -c 'import json, sys; p = json.load(open(sys.argv[1])); p["customers"]["extra"] = 1; json.dump(p, open(sys.argv[1], "w"))' /etc/arcforge/platform/plan-stacks
try "needs exactly class and a data directory" tofu/customers data
cp /tmp/plan-stacks.saved /etc/arcforge/platform/plan-stacks

echo "== 10. Installed frozen release inspection: real root policy and HTTP transport, no effect"
# Reuse push's authenticated live plan job. P is the older main commit c;
# main is now a, while admitted base b -> C=d diverges from main.
release_policy=/etc/arcforge/platform/release-sources
cat >"$release_policy" <<'JSON'
{"version":1,"sources":{"prod-arc-node":{"repository":"arcforgelabs/platform","releaseRef":"refs/heads/release/2026.11.10","baseSha":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb","candidateSha":"dddddddddddddddddddddddddddddddddddddddd","candidateTree":"798b600584b1e72e2960f5ba5b7e62d8fe0aeb11","qualificationSha":"dddddddddddddddddddddddddddddddddddddddd","toolingSha":"cccccccccccccccccccccccccccccccccccccccc"}}}
JSON
chmod 0600 "$release_policy"
release_inspect() {
  local token
  rm -f /tmp/sops-ran /tmp/sdrun.args
  token="$(mint push '{"sha":"cccccccccccccccccccccccccccccccccccccccc","workflow_sha":"cccccccccccccccccccccccccccccccccccccccc","job_workflow_sha":"cccccccccccccccccccccccccccccccccccccccc"}')" || return
  "$lib/platform-plan-gate" --release-source prod-arc-node <<<"$token" >/tmp/release.out 2>/tmp/release.err
}
release_quiet() {
  [ ! -e /tmp/sops-ran ] && [ ! -e /tmp/sdrun.args ]
}
release_inspect; code=$?
# Exact inspection JSON is neither checkout/main-code nor an apply commit.
if [ "$code" = 0 ] && release_quiet && python3 -I - /tmp/release.out <<'PYRELEASE'
import json, sys
with open(sys.argv[1]) as f:
    result = json.load(f)
expected = {
    "kind": "arcforge.release-source/v1", "stack": "prod-arc-node", "effectAuthorized": False,
    "repository": "arcforgelabs/platform", "releaseRef": "refs/heads/release/2026.11.10",
    "baseSha": "b" * 40, "candidateSha": "d" * 40,
    "candidateTree": "798b600584b1e72e2960f5ba5b7e62d8fe0aeb11",
    "qualificationSha": "d" * 40, "toolingSha": "c" * 40,
}
assert result == expected and result["effectAuthorized"] is False, result
PYRELEASE
then
  pass "installed --release-source accepts protected divergent C=Q, independent P and exact tree, without decrypting or starting a unit"
  cat /tmp/release.out
else
  fail "release inspection ($code): $(cat /tmp/release.err /tmp/release.out)"
fi
# Feed the actual success object into the existing unexpected-gate-output
# consumer test below; even a successful inspection must never authorize it.
release_printed="$(cat /tmp/release.out)"
release_refused() { # <expected diagnostic> <case label>
  local code
  release_inspect; code=$?
  if [ "$code" = 1 ] && [ ! -s /tmp/release.out ] && release_quiet && grep -Fq -- "$1" /tmp/release.err; then
    pass "installed --release-source refused $2 with empty stdout and no effect: $(cat /tmp/release.err)"
  else
    fail "release refusal $2 expected '$1' ($code): $(cat /tmp/release.err /tmp/release.out)"
  fi
}
for flag in release-moved release-unprotected; do
  touch "$fake/$flag"
  release_refused "the protected release branch is missing, unprotected or moved from C" "$flag"
  rm -f "$fake/$flag"
done
chmod 0620 "$release_policy"
release_refused "$release_policy is not a root-owned file" writable-policy
chmod 0600 "$release_policy"
chown platform-runner:platform-runner "$release_policy"
release_refused "$release_policy is not a root-owned file" runner-owned-policy
chown root:root "$release_policy"
mv "$release_policy" /tmp/release-sources.link-target
ln -s /tmp/release-sources.link-target "$release_policy"
release_refused "$release_policy is not a root-owned file" symlink-policy
rm -f "$release_policy"
mv /tmp/release-sources.link-target "$release_policy"
chmod 0775 /etc/arcforge/platform
release_refused "/etc/arcforge/platform is not a root-owned directory" writable-policy-directory
chmod 0755 /etc/arcforge/platform
rm -f "$release_policy"
release_refused "FileNotFoundError: [Errno 2] No such file or directory: '$release_policy'" missing-policy

# A gate that prints nothing, or anything else, plans nothing.
cp "$lib/platform-plan-gate" /tmp/gate.saved
for line in "" "main-code" "checkout extra" "$release_printed"; do
  printf '%s\n' "$line" >/tmp/odd-gate.out
  printf '#!/bin/sh\ncat >/dev/null\ncat /tmp/odd-gate.out\n' >/tmp/odd-gate
  install -o root -g root -m 0700 /tmp/odd-gate "$lib/platform-plan-gate"
  rm -f /tmp/sops-ran /tmp/sdrun.args
  out="$(runner_sudo /usr/local/sbin/platform-tofu plan tofu/bootstrap <<<"$(mint honest)" 2>&1)" && fail "planned with gate line '$line'" ||
    { grep -q 'the gate gave no source' <<<"$out" && [ ! -e /tmp/sops-ran ] && [ ! -e /tmp/sdrun.args ] &&
      pass "a gate line '$line' plans nothing and decrypts nothing" || fail "gate line '$line': $out"; }
done
install -o root -g root -m 0700 /tmp/gate.saved "$lib/platform-plan-gate"

echo "== 11. Installed dormant exact PR source: real App helper and archive HTTP transport"
# This is the internal owner contract, not a new admitted CLI/plan route.
# The existing container guard, root install and throwaway App signing key
# above apply. No module, token, transport or archive method is mocked.
rm -f /tmp/sops-ran /tmp/sdrun.args "$fake/codeload-auth"
if python3 -I - "$fake" <<'PYEXACT'
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import urllib.error

assert os.geteuid() == 0 and Path("/.dockerenv").is_file(), "container root only"
loader = importlib.machinery.SourceFileLoader("installed_plan_source", "/usr/local/libexec/platform-runner/platform-plan-source")
source = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(source)
fixture = Path(sys.argv[1])
with tempfile.TemporaryDirectory(prefix="exact-pr-", dir="/run/platform-tofu") as directory:
    archive = Path(directory) / "source.tar"

    def build():
        return source.build_exact_pr_source(787, "1" * 40, "a" * 40, "b" * 40, "f" * 40, str(archive))

    expected = {"repository": "arcforgelabs/platform", "pullRequest": 787,
                "headSha": "1" * 40, "baseSha": "a" * 40,
                "candidateSha": "b" * 40, "candidateTree": "f" * 40}
    assert build() == expected
    assert archive.stat().st_mode & 0o777 == 0o600
    with tarfile.open(archive) as tar:
        assert tar.extractfile("./tofu/github/exact-pr.tf").read() == b"# EXACT-PR-MERGE-CODE\n"
    requests = [json.loads(line) for line in (fixture / "app-token-requests").read_text().splitlines()]
    assert requests[-1] == {"permissions": {"contents": "read", "pull_requests": "read"}, "repositories": ["platform"]}
    assert not (fixture / "codeload-auth").exists(), "App token forwarded to codeload"
    print("PASS: installed builder composes exact merge archive through real token/API/redirect transport")

    accepted = archive.read_bytes()
    try:
        build()
        raise AssertionError("replaced accepted archive")
    except FileExistsError:
        assert archive.read_bytes() == accepted
    print("PASS: installed exact source preserves existing accepted output")
    archive.unlink()

    cases = [
        ("exact-moved", source.Refused, "same-repository"),
        ("exact-move-on-download", source.Refused, "same-repository"),
        ("tarball-unsafe", source.Refused, "unsafe path"),
        ("redirect-other-commit", source.Refused, "tarball redirect is for"),
        ("redirect-elsewhere", source.Refused, "tarball redirects to"),
        ("exact-no-pr-permission", urllib.error.HTTPError, "403"),
    ]
    for flag, error_type, reason in cases:
        (fixture / flag).touch()
        try:
            try:
                build()
                raise AssertionError(f"accepted {flag}")
            except error_type as error:
                assert reason in str(error), (flag, str(error))
            assert not archive.exists(), f"partial source survived {flag}"
            assert not Path("/tmp/sops-ran").exists() and not Path("/tmp/sdrun.args").exists()
            assert not (fixture / "codeload-auth").exists()
            print(f"PASS: installed exact source refuses {flag}, leaving no output or effect")
        finally:
            (fixture / flag).unlink()
            if (fixture / "exact-moved").exists():
                (fixture / "exact-moved").unlink()
PYEXACT
then pass "installed exact PR source transport and refusal boundaries"; else fail "installed exact PR source transport"; fi
# The internal callable is intentionally unavailable through the installed CLI.
if "$lib/platform-plan-source" --exact-pr-source 787 >/tmp/exact-cli.out 2>/tmp/exact-cli.err; then
  fail "installed CLI enabled exact PR source"
else
  [ ! -s /tmp/exact-cli.out ] && grep -Fq 'platform-plan-source <main commit>' /tmp/exact-cli.err &&
    [ ! -e /tmp/sops-ran ] && [ ! -e /tmp/sdrun.args ] &&
    pass "installed CLI remains closed, with no decrypt or unit start" || fail "unexpected exact-source CLI refusal"
fi

echo
[ "$fails" = 0 ] && echo "ALL PASS" || { echo "$fails FAILED"; exit 1; }
