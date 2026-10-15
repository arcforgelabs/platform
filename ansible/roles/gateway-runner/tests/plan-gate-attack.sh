#!/usr/bin/env bash
# pass and fail always succeed, so A && pass || fail is safe here.
# shellcheck disable=SC2015
# Attack test for platform#56: a branch must not get any stack's state
# passphrase by editing the plan workflow. Run it as root in a throwaway
# container, never on a real host, with the role and the workflows mounted:
#
#   docker run --rm -v "$PWD/ansible/roles/gateway-runner:/role:ro" \
#     -v "$PWD/.github/workflows:/workflows:ro" ubuntu:24.04 /role/tests/plan-gate-attack.sh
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

need=()
for pkg in python3 openssl sudo curl; do command -v "$pkg" >/dev/null || need+=("$pkg"); done
python3 -c 'import yaml' 2>/dev/null || need+=(python3-yaml)
if [ ${#need[@]} -gt 0 ]; then
  apt-get update -qq >/dev/null && apt-get install -y -qq "${need[@]}" >/dev/null 2>&1
fi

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
for stack in bootstrap github worker; do
  printf 'AWS_ACCESS_KEY_ID=plan-id-%s\n' "$stack" >"/etc/arcforge/secrets/platform/plan/$stack.env"
  echo 'passphrase: ENC[test]' >"/etc/arcforge/platform/tofu-state/$stack.sops.yaml"
done
echo 'localhost 172.105.161.15/32' >/etc/arcforge/platform/ip-deny
# sops prints a marked passphrase and notes that it ran; systemd-run records.
printf '#!/bin/sh\ntouch /tmp/sops-ran\necho SECRET-PASSPHRASE-0123456789abcdef0123456789\n' >/tmp/fake-sops
install -o root -g root -m 0755 /tmp/fake-sops /opt/platform-tools/bin/sops
printf '#!/bin/sh\nprintf "%%s\\n" "$@" >>/tmp/sdrun.args\ncat >/dev/null\n' >/tmp/fake-systemd-run
install -o root -g root -m 0755 /tmp/fake-systemd-run /usr/local/bin/systemd-run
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
as_runner mkdir -p "$co/tofu/bootstrap" "$co/tofu/github" "$co/tofu/worker"
runner_temp=/var/lib/platform-runner/runner/_temp

# Run one step's script the way the runner does: bash -e -o pipefail, as the
# runner user, in the checkout, with the job's environment.
run_step() { # <workflow file> <scenario for the token service>
  local script env_file
  script="$(mktemp /tmp/step.XXXXXX)" env_file="$(mktemp /tmp/env.XXXXXX)"
  python3 -I - "$1" "$script" "$env_file" <<'PY'
import shlex, sys, yaml
doc = yaml.safe_load(open(sys.argv[1]))
step = next(s for s in doc["jobs"]["plan"]["steps"] if s.get("name") == "Plan each stack on the gateway")
open(sys.argv[2], "w").write(step["run"])
env = {**doc.get("env", {}), **step.get("env", {})}
open(sys.argv[3], "w").write("".join(f"{k}={shlex.quote(str(v))}\n" for k, v in env.items()))
PY
  chmod 0644 "$script" "$env_file"
  rm -f "$runner_temp"/* /tmp/sdrun.args /tmp/sops-ran
  # shellcheck disable=SC2016 # expanded by the inner bash
  (cd "$co" && as_runner env -i PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    HOME=/var/lib/platform-runner/runner RUNNER_TEMP="$runner_temp" GITHUB_STEP_SUMMARY="$runner_temp/summary.md" \
    ACTIONS_ID_TOKEN_REQUEST_URL="http://127.0.0.1:8765/oidc?scenario=$2" \
    ACTIONS_ID_TOKEN_REQUEST_TOKEN=test-request-token \
    GITHUB_WORKFLOW_REF="arcforgelabs/platform/.github/workflows/plan.yml@refs/pull/7/merge" \
    bash -c 'set -a; . "$1"; set +a; exec bash --noprofile --norc -eo pipefail "$2"' step "$env_file" "$script")
}

echo "== 1. The real plan step from main's plan.yml, on an honest pull request"
out="$(run_step "$fake/main.yml" honest 2>&1)"; code=$?
[ "$code" = 0 ] && pass "main's plan step succeeded" || fail "main's plan step failed ($code): $out"
for stack in tofu/bootstrap tofu/github; do
  grep -qx "$stack" /tmp/sdrun.args 2>/dev/null && pass "a plan unit started for $stack" || fail "no plan unit for $stack: $out"
done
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
out="$(run_step "$fake/branch.yml" branch 2>&1)"; code=$?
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
try "is not the one on main" tofu/bootstrap branch '{"check_run_id": null}'
try "not in /etc/arcforge/platform/plan-stacks" tofu/worker honest
try "may not plan" tofu/bootstrap honest '{"event_name": "pull_request_target"}'

echo "== 4. A stack whose state holds a secret: planned from main only"
cp /etc/arcforge/platform/plan-stacks /tmp/plan-stacks.role
python3 -c 'import json; p = json.load(open("/tmp/plan-stacks.role")); p["worker"] = "main"; print(json.dumps(p))' >/etc/arcforge/platform/plan-stacks
try "planned only from main" tofu/worker honest
rm -f /tmp/sops-ran /tmp/sdrun.args
out="$(runner_sudo /usr/local/sbin/platform-tofu plan tofu/worker <<<"$(mint push)" 2>&1)" &&
  grep -qx tofu/worker /tmp/sdrun.args && pass "main's workflow on a push to main plans it" || fail "push to main: $out"
cp /tmp/plan-stacks.role /etc/arcforge/platform/plan-stacks

echo "== 5. Without the check run id, the gate finds the job on this runner by run"
rm -f /tmp/sdrun.args
out="$(runner_sudo /usr/local/sbin/platform-tofu plan tofu/bootstrap <<<"$(mint honest '{"check_run_id": null}')" 2>&1)" &&
  grep -qx tofu/bootstrap /tmp/sdrun.args && pass "planned, bound by run and runner id" || fail "fallback: $out"

echo "== 6. The gate trusts only root's files"
chown platform-runner /etc/arcforge/platform/plan-stacks
try "not a root-owned file" tofu/bootstrap honest
chown root /etc/arcforge/platform/plan-stacks
chmod 0755 /run/platform-runner
try "must be mode 700" tofu/bootstrap honest
chmod 0700 /run/platform-runner

echo
[ "$fails" = 0 ] && echo "ALL PASS" || { echo "$fails FAILED"; exit 1; }
