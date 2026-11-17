# Leak guard test examples

Made-up examples for `test-leak-guard.py` (platform#1306 step 6). This is
test data, not a twin: no job copies real data into it, and nothing here
names a real person, customer or address.

- `names.txt`: made-up name forms, one per line.
- `deny-hashes.txt`: their digests, built with
  `scripts/public-guard/denylist.py` and the made-up test key of
  `test-leak-guard.py`. The test builds it again and fails if it differs.
- `pr/`: GitHub API answers for one made-up pull request.
- `workflows/`: workflow files that pass or fail the public runner rule.

Secret shapes and public addresses are not stored here. The test builds them
from parts at run time, so the secret scanners of this repo do not see them.
