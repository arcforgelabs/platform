# Customer files

Keep only this guide in the public folder. Put real records, access lists and
handover notes in the approved private storage. Never paste them into public
issues, pull requests or test output.

For local tests, use [made-up examples](../scripts/public-repo/examples/README.md).
Run `python3 -I scripts/customers/test-forms` to check how the reader works.
The [form checker](../scripts/customers/forms.py) lists the fields it accepts.

## Names (platform#514)

Use the private inventory when you look up an ID or make a new one. Run
`scripts/customers/client-id --dir "$PRIVATE_CUSTOMERS" new` in a private
workspace. The folder must contain the full set of records.

## Many boxes per account (version 2)

One account can own several boxes. Each box has its own ID. Keep retired IDs
in the private record so nobody uses them again.

### One state for each box

Each box has its own OpenTofu workspace. Use the approved gateway tools to
check a plan against the private records before applying it. An empty public
folder tells you nothing about which boxes are running.

### Pilot for group-based support SSH

Keep the support roster with the private records. For tests, use the
[disabled roster](../tofu/customers/tests/fixtures/support-ssh-disabled.json).

### Retired test box c0test

The old test box is retired. Use a made-up record for tests.

### Golden test account removal

Keep removal records in the private journal. Leave the old IDs reserved.
