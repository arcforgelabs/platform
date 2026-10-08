# Vision

`arcforgelabs/platform` is the one place where Arc Forge infrastructure is defined and changed. It serves the enterprise OpenClaw customers who run on that infrastructure.

When it is finished:

- Every provider resource, cluster workload and host setting is code in this repo. If it is not here, it should not exist.
- A merged pull request is the only way production changes. Machines apply it; a person reviews and approves it.
- Every deploy leaves a record that nobody can edit, keyed by commit.
- Agents do the work through pull requests and issues. Samuel approves, and is called only when a decision needs a person.
- Production can be rebuilt from empty with this repo, the backups and the sealed recovery kit. The rebuild is rehearsed, not assumed.
- No workstation is special. Production never depends on one, and no secret value lives in this repo unencrypted.
