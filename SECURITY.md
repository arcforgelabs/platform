# Security policy

Platform is the infrastructure code of Arc Forge. This file says how to report a weakness, what we treat as a weakness, and what this repository holds and does not hold.

## Report a weakness

Report in private first.

- Use a private [GitHub security advisory](https://github.com/arcforgelabs/platform/security/advisories/new) for this repository.
- For a weakness that is not in this repository, or if you are not sure, follow the [Arc Forge security policy](https://github.com/arcforgelabs/.github/blob/main/SECURITY.md).

Do not open a public issue or pull request that shows an unfixed weakness, a way to use it, or a secret. We can hide or remove such a post and move the report to the private path.

Never send a credential, in full or in part. If you found one, tell us where it is. Do not copy it.

We do not run a paid bug bounty.

### What a good report holds

- What you found, and why it is a security matter.
- The file, the stack or the role, and the commit.
- Steps that show it on the latest `main`.
- The effect: which boundary below is crossed.
- A fix or advice, if you have one.

## How we handle a report

1. We confirm the report in private.
2. We write the fix in private.
3. We apply the fix to the live systems first.
4. We publish the fix and, when it helps others, an advisory.

A fix for a live weakness is applied before it is published. So a commit that closes a weakness can reach `main` after the live systems already run it.

## Status

The repository is in the middle of a split (#1306). Until it ends, three statements below describe the design, not yet the live state:

- **People and agents are separate identities** is being built (#1306 step 1).
- **Approval is an act of a person** is being built (#1306 step 1).
- **What this repository does not hold** becomes true for the public code repo only. Until the move, this private repository holds both the code and the private records. After the move, it keeps the private records, and the code lives in the public repo ([code and data contract](docs/code-data-contract.md)).

A way across one of these boundaries is still a weakness. Report it.

## Trust model

The design is public on purpose. Its safety must not depend on a reader who does not know it. A report that only says "this file tells an attacker how the system is built" is not a weakness by itself.

These are the boundaries. A way across one of them is a weakness.

- **Merge is not deploy.** A change reaches a live system from a reviewed commit on `main`, with a Deploy record, through the gateway or the separately admitted [one-box runner canary](scripts/runner-canary/README.md#production-admission). A way to run unreviewed code or expand the canary's write scope is a weakness.
- **Required checks.** A way to pass the required check when a selected check did not run or did not pass is a weakness.
- **People and agents are separate identities.** Each person and each agent has its own account and key on the gateway. A way for one identity to act as another is a weakness.
- **Approval is an act of a person.** A step that needs an approval takes it from a hardware key sign-in. A way to make that step run with no such approval is a weakness.
- **Secret values are not in this repository.** The tree holds names, public keys and encrypted start-up material only. A readable secret value in the tree or its history is a weakness.
- **Customer separation.** One customer's Gateway and data must not be reachable from another customer's Gateway. A way across is a weakness.
- **Fixed command lists.** An operator account on the gateway can run a fixed list of commands. A way to run something else as root from such an account is a weakness.

## What usually is not a weakness

- A design fact that this repository shows on purpose: host roles, access rules, policy text, runbooks, names of secrets, public keys.
- Something that needs an identity which already has that power, for example the owner with a hardware key.
- Output of a scanner with no steps that show an effect on a boundary above.
- A weakness in upstream OpenClaw. Report it to [openclaw/openclaw](https://github.com/openclaw/openclaw/security).
- A dependency report with no path to a boundary above.

If you are not sure, report in private.

## What this repository does not hold

Live state is kept in a private place and is not part of this tree: customer records, the live inventory, staff lists, secret registers, deploy records and open exceptions. Examples in this tree use made-up values.
