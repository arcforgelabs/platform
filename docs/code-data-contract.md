# Code and data contract

The gateway runs installed Platform code. The production inventory and order journals belong in a separate private repository.

## Machine lifecycle boundary

Customer files describe logical boxes. For [server retirement](operations/server-retirement.md), migrate active instance selection and retired machine records to the registry before handing over writes. Readers must use a single authoritative generation. Never fall back to an old checkout after handoff. Existing readers keep their current contract until migrated.

## Three repos, as settings

The gateway tools do not write a repo name into each tool. They read three settings from `/etc/arcforge/platform/runner.json` (the `gateway-runner` role writes it):

| Setting | Role variable | What it holds | Production configuration |
|---|---|---|---|
| `repo` | `platform_runner_repo` | The code that the gateway runs | this repo |
| `tracker_repo` | `platform_tracker_repo` | order-runner journals, as issues (deploy journals are on the gateway) | private tracker |
| `data_repo` | `platform_data_repo` | `customers/`, the customer files | private inventory |

`platform-github-token repos()` reads them. A missing key is the code repo, so a `runner.json` from before this contract still works. All three repos have one owner, because one GitHub App installation serves them. A bad name or another owner is refused.

Only readers that opt in to separate data may consume the production configuration. They verify private ownership, main ancestry and a complete customer tree. The order writer checks the destination before each change. A missing input stops processing.

Who uses which setting today:

- `platform-order-runner` writes its journal to the tracker repo and its one-file pull request to the data repo. Each repo gets its own token, with only the permissions of its roles: the code repo is read, the tracker gets `issues`, the data repo gets `contents`, `pull_requests` and `checks`. One repo with more than one role gets the permissions of each role.
- `scripts/status-board.py --tracker owner/name` reads the issues of another tracker repo.

## Form versions

Each customer file names its form on one top-level line:

```yaml
form: 1
id: c7k2mq
```

`scripts/customers/forms.py` is the one home of the list of forms. The code at a commit accepts two forms: the current form (`CURRENT`) and the form before it. A file with no form line is form 0. Form 0 is the file from before this contract, and its fields are the same as form 1.

| Form | Fields | Accepted by code with `CURRENT = 1` |
|---|---|---|
| 0 | As form 1, no form line | Yes (previous) |
| 1 | `customers/README.md` | Yes (current) |

To change the form of the files:

1. Write the new form into `forms.py` (`CURRENT` goes up by one) and into every reader, in one pull request. That code accepts the new form and the form before it.
2. Move each file to the new form, by pull request. A file two forms back fails the check.

The order runner writes its own form (`FORM` in `platform-order-runner`). When it adds a box to a form 0 file, it writes the file at its form. It reads a form 0 file that it wrote before, byte for byte.

## A code and data pair

A pair is one code commit and one data commit. Each tool that reads a customer file checks the pair before it acts:

- It executes `scripts/customers/forms.py` from the root-custodied successfully installed source snapshot, not Python from the data checkout or a matching hash literal. A private job marker selects only among installed snapshots; it grants no command authority. The checker validates every customer file (fields, strict types, nesting, IDs and paths) before Ansible and rejects templates, executable YAML, aliases, duplicate fields and unsupported syntax.
- It refuses the run when the code commit has no form list, when the code does not accept the form of the file, or (order runner) when the code does not accept the form that the runner writes.

The refusal says `unsupported code and data pair`. The tools that check are `platform-customer-gateway` (every box run that reads a customer file) and `platform-order-runner` (stage 1, before it writes the file).

Each journal keeps the pair. The order runner writes one line at stage 3 and at stage 9:

```text
Commit pair: code `arcforgelabs/platform@<sha>`, data `<private-repo>@<data-sha>`, customer file form 1.
```

A journal made from the form has a **Data commit** field for the same purpose. Record both full commits in the private journal.

## Trusted checks of the data

A pull request or a push to main that changes `customers/` runs `.github/workflows/data.yml`. That thin caller calls the reusable `.github/workflows/data-checks.yml` at one pinned main commit, named twice: in its `uses:` line and as `checker_commit`. The job checks out the checker at that commit, refuses a commit that is not on main, and runs `forms.py check` on the data under test. So a pull request cannot change the checker that judges it. To move the pin, change both names to a newer main commit in one reviewed pull request; `scripts/customers/test-forms` checks that they match. The customers lane also runs `forms.py check` from the candidate commit.

## Separate customer storage

Public code keeps its required checks. Private Actions stay disabled. The installed order writer compares the full parent and head inventories, reads every form, checks the one generated file, and verifies the squash. A retry checks ancestry and current bytes again. It must never post order data to public issues.

Billing and user sync resolve private main once per pass. For inventory stacks use the installed reviewed plan. A normal plan and a profile plan have separate receipts. A different code or data commit requires a new plan. Direct caller checkout plans, special release artifacts and workspaces without a matching plan producer stay closed. The order runner retains its own exact saved-plan checks.

For the first switch, verify the local handoff again and use the direct full-role job with the private journal `gateway-1306-private`. Its attended status checks the installed source, both reader pins, private inventory, journal labels and the scoped GitHub App grant. It makes no customer or journal change. Verify the reported data revision against private main before removing any public files.

The follow-up journal `gateway-1306-readers` reports `private_inventory` separately.
A missing order installation keeps `customer_handoff` unverified and the order
reader blocked. The active reader and private writer checks can still finish.
This evidence neither promotes a cut nor authorizes an order. Keep the legacy
cut blocked until the [promotion checks](releasing.md#promote-a-cut) pass.

If validation fails, hold removal and stop new order work. Preserve private main and both receipts. Use a reviewed newer main that restores the last working reader while retaining private destinations. If the install did not finish, use the direct recovery procedure in [gateway access](gateway-access.md). Never restore a public writer, copy private updates back to public main, or rewind a data commit to undo code.

## Installed source and private jobs

The tool shelf's successful attended installation retains the whole reviewed
source tree and a root-only verified-install receipt. `platform-approved-source`
revalidates custody, immutability and its complete content manifest before
selecting a checker or making a private job copy. There is no executable-path
allowlist, target-side attended candidate route or newest-main code fallback. Source floors, `current`, and sync
pins alone never activate source. Mutable `.terraform`, plans and secrets stay
in the private job copy, outside the retained snapshot. See
[gateway access](gateway-access.md#privileged-source-installation-and-approved-automation).

A promoted order cut and a users-sync pin select already-installed source.
Customer data remains a separate exact commit: new customer files do not install
new playbooks, Python, providers or permission owners. The source approval is
not a promise that all subsequently downloaded runtime artifacts are protected.

## Verify a customer data handoff

For step 9, compare approved local snapshots before switching readers.
Use two complete checkouts and full commit IDs. The command reads committed
files only. It checks the customer forms, filenames and the contents of
every file under `customers/` without printing customer details.

```sh
python3 -BI scripts/customers/verify-handoff "$SOURCE" "$SOURCE_SHA" "$DEST" "$DEST_SHA"
```

This check does not copy files, verify repository access or prove which
commit a running service reads. Confirm those separately before cutover.
