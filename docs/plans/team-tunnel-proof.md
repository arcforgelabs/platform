# Disposable team connector proof (#848, #890)

This is a release-only live test, not CI acceptance. Source support is not
installation, provider permission acceptance or a passing connector test.
Do not apply work-gateway as a probe: it provisions paid bare metal.

## Existing options and owner

Cloudflare's maintained tunnel API supports create, PATCH secret and delete;
stock cloudflared supports --token-file and JSON registration events. Those
are sufficient; no custom connector, service, shell sudo, new credential,
Tofu stack or new root executable is required. The installed fixed wrappers
previously admitted no disposable proof. Extend platform-team-gateway and its
existing main-only platform-customer-gateway owner, shared role lock and team
lock. The existing certificate client, forced selector and exact sudo rule
admit only the two new operations. Ordinary operators retain the same wrapper.
Aegis remains off; installation does not enable either identity or disabled guests.

References inspected:
- [Cloudflare tunnel edit API](https://developers.cloudflare.com/api/resources/zero_trust/subresources/tunnels/subresources/cloudflared/methods/edit/)
- [cloudflared registration control](https://github.com/cloudflare/cloudflared/blob/master/connection/control.go)
- Installed cloudflared 2026.8.2 run --help: --token-file; --output json.

## Custody and effects

Only prod-forge-gateway executes this operation after reviewed merge, the
parent's Deploy/admission and coordinator slot. Only the Cloudflare field in
root-owned 0600 apply/work-gateway.env is read. No parent read, mint, plan
credential, DNS, Access, R2, customer, host or paid compute operation occurs.
Account is fixed to fdc03af65091401927c0557d895df743; tunnel name is fixed to
platform-848-connector-proof. An existing name refuses adoption or deletion.
PATCH/DELETE require the just-created UUID and rechecked account/name/config.
No public hostname or ingress route is created. Local config is 404 only.
The clean main snapshot is fetched by the existing owner before secret access.

The proof uses the same 32-byte secret and {a,s,t} protocol as candidate
3ed1d6cf1fcf354469414fd9b7bb6ee2a26f7cc1; it does not change #890 or execute
unmerged code with credentials. Offline provider-refresh/encoding tests remain
the evidence connecting that candidate's output to the protocol. This helper
can merge and install first while #890 stays draft. Then live protocol evidence
can inform its review; #890 is not a prerequisite for this operation.

## Later execution (parent owner only)

1. Merge this independent helper after exact-head review and required CI.
   Install through the already admitted platform-role-self main stage with a
   Deploy. Verify /usr/bin/cloudflared 2026.8.2 exists on prod-forge-gateway;
   this PR does not install/download it. Missing binary/version is a blocker,
   to resolve through its reviewed package owner, never an ad-hoc download.
2. With the parent's approved disposable create/rotate/delete scope, private
   effect admission, fresh fingerprint and slot, use ordinary operator:
      sudo -n platform-team-gateway tunnel-proof <full-merged-main-SHA>
      Or the existing certificate transport's literal command:
      846 team-tunnel-proof <full-merged-main-SHA>
      Source selectors are not evidence that the live installation admits them.
3. Require sanitized receipt: intended=registered, wrong-account=denied,
   wrong-tunnel=denied, rotated-old-new-process=denied,
   rotated-new-positive-control=registered, proof=passed, cleanup=confirmed.
   Every attempt has a distinct process and token file. Negative controls
   require explicit edge Unauthorized registration response; timeout, parsing
   error, missing executable or generic server error is INCONCLUSIVE, not denial.
4. Record the receipt, helper main SHA, #890 candidate, binary version and
   Deploy in #890 Evidence. No live acceptance ran during source development.

Rotation means changing the disposable tunnel secret, not revoking the API key.
It tests NEW connector registration with the old token. An already registered
connector may survive rotation; the receipt records only whether its process
was still running immediately afterwards. That is explicitly NOT proof of
continued registration or serving traffic, nor a guarantee of disconnect.
The helper then terminates its own connectors. Do not claim session termination
from a new-registration rejection. No customer session is tested or affected.

## Interrupted or uncertain effects

The private durable journal is
/var/lib/platform-customer-gateway/tunnel-proof/receipt.json (0600, parent 0700).
Creation intent is fsynced before POST. No automatic create retry or automatic
adoption occurs. Any existing journal blocks another run, including a completed
run: this is a one-shot proof, not a recurring service. Preserve it as evidence.
Secrets/tokens exist only in memory and 0600 files under a 0700 /run directory;
no secret is in argv, inherited environment, journal or persisted connector log.
Raw process output is parsed in memory into allowlisted observations only.
Future inconclusive attempts also retain a separate diagnostics[label] object:
reason is eof, buffer-limit or deadline; child_returncode_before_close is an
integer or null (exit not yet observed); output_shape contains only the booleans
saw_json_object, saw_unparseable_line, saw_server_registration_error and
has_unterminated_tail. No log text or payload is retained. A tail is never a
verdict; a server-registration error alone is not denial. These diagnostics
do not establish the cause of Deploy #932 or permit a retry/journal reset.

Known UUID cleanup rechecks identity and deletes only that disposable tunnel:

    sudo -n platform-team-gateway tunnel-proof-cleanup <full-merged-main-SHA>

Certificate selector: 846 team-tunnel-proof-cleanup <full-merged-main-SHA>.
Cleanup first GETs; absent/deleted confirms completion, otherwise delete only
a matching target. A lost delete response is reconciled through that GET,
not a fresh create. A lost POST response with no confirmed UUID refuses cleanup:
the parent must reconcile the exact fixed name/provider audit through an
admitted read route; no root shell or guessed UUID is permitted. SIGKILL/host
loss cannot run finally; treat journal cleanup=pending as a concrete blocker.
The wrapper timeout is not proof that all descendants stopped. Reconcile active
processes/resource custody before any further effect; no blind rerun/reset.

No evidence here proves DNS/TLS/Access, token permission scope, the application,
bare-metal capacity, recovery or #848 deployment completion. All remain with
the parent and their existing acceptance owners.
