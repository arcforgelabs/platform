## GitHub reads on the team server

For supported, non-sensitive GitHub reads of a repository already known to be public, prefer Octopool in normal host work. Before first use in a host session, run `env -u OCTOPOOL_URL -u OCTOPOOL_TOKEN -u OCTOPOOL_POOL /opt/arcforge/octopool/octopool whoami`. Proceed only if it reports `https://octopool.arcforge.au` and pool `maintainers`. Use the same environment cleanup for reads; for example:

```sh
env -u OCTOPOOL_URL -u OCTOPOOL_TOKEN -u OCTOPOOL_POOL \
  OCTOPOOL_NO_FALLBACK=1 /opt/arcforge/octopool/octopool gh api \
  repos/arcforgelabs/openclaw --jq .full_name
```

Use documented supported command shapes. If relay selection or the read fails, do not send the request to another relay or enroll a new client; use direct GitHub for the public read when allowed. Do not send private search terms or headers to the relay.

Use authenticated GitHub directly for private repositories, unknown visibility, viewer-specific permission data, branch rules, and authoritative review or merge checks. Keep the separate protected Platform publication and landing workflow intact; never bypass its guard. Do not use cached board data for decisions: verify the current exact PR head, applicable rules, and check publisher, run and attempt against GitHub. Leave native Sessions-board routing unchanged. Do not change PATH, alias gh, or make host credentials available to isolated workers.
