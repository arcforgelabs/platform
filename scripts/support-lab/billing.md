# Local billing on Windows and Ubuntu WSL

The full lab uses a separate local service for Stripe test Checkout and
Metronome sandbox credits. Only install it from trusted code. It runs the
Worker's topUpsFrom, createTopUp and creditEvent functions. A private SQLite
database applies the credit top-up migration and implements the D1 calls used
by those functions. The preview runs creditsRoute with its owner check.
The lab's identity selector is for local testing only.

## Install or update

1. Use the full Ubuntu WSL lab with the default arcforge-local-pilot user.
   Install the frozen ui dependencies on Windows. Use PowerShell 7.3 or newer.
2. Use the existing Windows user DPAPI file at
   `%LOCALAPPDATA%\ArcForge\BillingSandbox\sandbox.dpapi`. Its encrypted
   value is a JSON object with stripeAccount, stripeKey and metronomeSandboxKey.
   Only use sandbox credentials. For rotation on this workstation run
   `pwsh -NoProfile -File "$env:LOCALAPPDATA/ArcForge/BillingSandbox/Billing.ps1" -Save`
   and repeat installation. The helper is local to the workstation.
3. From the repository root run
   `pwsh -NoProfile -File scripts/support-lab/install-billing.ps1 -PriceId <test-price-id>`.
   The price must be a one-time, active A$50 AUD exclusive-tax price in the test
   account. The installed price ID is also in the adjacent local file named price.
   The installer bundles reviewed source with pinned dependencies and verifies
   Node against the preview digest. Reinstall when private provider code changes.
   Editing the browser preview does not rebuild code that reads credentials.
4. Run `wsl bash ui/preview`. For an already running lab use
   `wsl bash scripts/support-lab/lab full-preview` after first installation.
   Normal UI edits still use `wsl bash ui/preview --refresh`.

The Windows helper passes bindings through stdin to systemd-creds. The
encrypted WSL copy lives in /run on tmpfs and systemd loads it into the
private service. Only that service can access its database under
/var/lib/arc-billing. Local administrators can access both. The preview
connects through a group-restricted Unix socket. It receives a checkout link,
pack list, balance and paid invoice summaries. Keep checkout URLs private.

## Verify

Open [Billing](http://127.0.0.1:32886/billing?account=c7k2mq) as North Shore's
owner. Record the starting balance. Choose Add credits and verify Stripe shows
Sandbox. Use [Stripe test details](https://docs.stripe.com/testing) and an
Australian test address. Check for A$55 paid, including A$5 GST, and a balance
increase of A$50. The browser refreshes the statement for one minute after
either payment or cancellation. Neither return URL grants credit.

The service runs the pinned Stripe CLI in test mode. It forwards signed
Checkout payment events to the production /webhooks/stripe handler on a
private loopback port. No external destination is registered. The signing
secret stays in process memory. The test Events API recovers pending payments
at startup and every five minutes. The signed counter in /status counts
successful CLI deliveries since the last restart, including retries.

Run `wsl bash ui/preview --charge-claw-day` to submit one synthetic claw day
against the local sandbox customer using chargeClawDay. It checks the active
draft price of A$10.91 before ingest. Repeat on the same UTC day to check
deduplication. Allow time for Metronome to update the prepaid balance.
The local preview chart is still sample data. This command does not measure
actual agent time or inference tokens. No usage is sent just by opening the lab.

Run `node --test e2e/private-billing.test.mjs e2e/fixtures/console.test.mjs`
from ui for offline tests. In WSL, check
`curl --unix-socket /run/arc-billing/billing.sock http://localhost/status`
for aggregate event, grant and invoice checks.

To disable, reconcile pending payments, stop platform-lab-billing, remove its
unit under /etc/systemd/system and /run/arc-billing-key/sandbox.cred, run
systemctl daemon-reload and restart the full preview. Keep the database for
reconciliation. Removing the Windows DPAPI file alone does not revoke a running
service or a provider key.
