# Synthetic Support Lab checks

Use [the opt-in driver](../../scripts/support-lab/ci.py) on a prepared, disposable, single-user Linux lab. It runs the existing [private draft check](../../ui/e2e/fixtures/support-lab-check.mjs) and [multiplayer check](../../scripts/support-lab/multiplayer.py) sequentially. It creates synthetic tickets, posts public replies **inside the local test inbox**, and inspects private notes. Keep production credentials, real conversations and external delivery channels off this host.

## What runs on a PR

The [UI checks](../../.github/workflows/ci.yml) run the Worker and PostgreSQL test projects, browser tests, demo state and the bundle comparison when their paths match. The [ticket tests](../../ui/worker/routes/tickets.test.ts) cover permission checks, simulated draft delivery and stale inputs. The model-backed cases are opt-in. A green PR does not prove real Chatwoot callbacks, model recall or two-person handover. Changes confined to `scripts/support-lab/` do not select the UI lane.

The extensions job runs the Chatwoot channel tests and offline driver checks. The full model run stays outside the required gate. To check the driver locally, run the following command.

```sh
python3 -B -I scripts/support-lab/ci_test.py
```

## Host contract

- Prepare a trusted, reviewed checkout with LF endings on x86-64 Linux with systemd, or equivalent WSL2. Follow the [kit requirements](../../scripts/support-lab/README.md) ahead of time. They include Podman, network namespaces, Bubblewrap, local PostgreSQL 16, Chatwoot CE and Sidekiq, and Ollama with the pinned 19 GB model. Allow room for inference and all services in addition to the model file.
- Start the kit and its dedicated gateway from the same revision as the checks. The [API option](../../scripts/support-lab/README.md#run-without-ollama) replaces the Ollama memory and model-file requirements. It uses a capped, test-only key delivered by the trusted host. Rebuild the preview after any source change. The preview must have the gateway attached at startup. Use only the seeded test identities and articles. The checks use loopback ports 32886 and 32900, the private draft socket and the kit's pinned Node 26.13.1 in the lab user's cache.
- Use one lab per run. Do not restart the lab or run other drivers concurrently. Keep the synthetic client profile private to the lab user. The host launcher opens the root-owned synthetic staff profile as standard input and drops privileges before running any checkout code. Only the multiplayer child receives this input. No credential belongs in CI settings, command arguments, artifacts or logs.
- The lab operator can run the following from the repository root in an existing trusted host management shell. Set `LAB_USER` to the non-root account used for the kit. This command does not start, install or stop services.

```sh
runuser -u "${LAB_USER:?set the lab user}" -- /usr/bin/python3 -I scripts/support-lab/ci.py --run \
  </var/lib/arc-support-lab/staff.json
```

Use `--run-api` on an API-backed host. This mode checks the local relay before
running the same two drivers.

The driver refuses root, missing gateway prerequisites, invalid profile permissions and incomplete proof. Each phase has a 20-minute timeout. Allow more than 40 minutes for the enclosing job. A pass requires follow-up recall, separation by customer, account and ticket, duplicate suppression and private-note visibility checks, then two distinct staff replies, a correction and exclusion of a private decoy. Child output is suppressed. Inspect the private lab journal on failure. Discard the disposable host after use because the kit retains data across stops. These tests use simulated Platform identities and local transport. Production authentication, Worker RPC bindings and tenant isolation need separate verification.

## Live CI on Boat

The [manual workflow](../../.github/workflows/support-lab.yml) takes one fresh
`boat-large` runner for at most 60 minutes. It accepts the current protected
main SHA on the first attempt only. The job waits four minutes for an operator.
Use a new dispatch for a new check. Pull requests keep their offline checks.

Use a trusted Linux workstation with the reviewed main checkout, authenticated
GitHub CLI and [Boat CLI](https://docs.boat.dev/ci) in the linked billing scope.
Check available included time before dispatch. Verify the existing plan covers
Large and the dedicated OpenAI key has its hard cap. Keep the workstation online.
Dispatch Support Lab on main with `source_sha` set to its full commit ID.
Pass the returned run ID and that same commit to the launcher. For example,
with a private key-only file outside the checkout, run

```sh
python3 -B -I scripts/support-lab/boat.py "$run_id" "$sha" <"$key_file"
```

The launcher matches the GitHub job to Boat's live sandbox, then runs the
[host setup](../../scripts/support-lab/boat-host) over SSH. Only a one-use lab
profile and a per-run relay token live there. Boat reverse forwarding connects
the gateway over loopback to the workstation's capped relay. The OpenAI key
stays on the workstation. Only the relay talks to the pinned API host.
The launcher prints token counts and elapsed seconds for each provider request.
The CI result requires both drivers and successful shutdown. On interruption,
cancel the exact workflow run, confirm Boat deleted its sandbox with
`boat ci job "$job_id"`, and check the job's reported cost.
