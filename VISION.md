# Vision

`arcforgelabs/platform` is the one place where Arc Forge infrastructure is defined and changed. It serves the enterprise OpenClaw customers who run on that infrastructure.

When it is finished:

- Every provider resource, cluster workload and host setting is code in this repo. If it is not here, it should not exist.
- Production changes come from merged pull requests. Independent review and required checks protect each change. An operator explicitly cuts each deployment from selected reviewed main source, for a named target and Deploy record, through the admitted gateway route. Merge alone never deploys.
- Every deploy leaves a record that nobody can edit, keyed by commit.
- Agents do the work through pull requests and issues within the approved goal. Routine delivery does not require repeated personal approval. Samuel decides new scope, secret-access grants and high-level security operations that require his YubiKey.
- Production can be rebuilt from empty with this repo, the backups and the sealed recovery kit. The rebuild is rehearsed, not assumed.
- No workstation is special. Production never depends on one, and no secret value lives in this repo unencrypted.
