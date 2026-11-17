# Test-line allocations

A change may add up to 400 net test lines (`.github/scripts/test-lines-budget.py`,
from upstream OpenClaw's test-line budget). Above that, add `<change>.txt` here:
one non-negative integer that covers the excess, with optional `#` comments, and
say in the pull request why the tests are needed. Only a record that the change
adds or raises gives credit. A merged record has no further effect and can be
deleted at any time. CI reports an excess as a warning.
