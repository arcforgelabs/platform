# Gatewayless runner canary admission

`admission.sql` creates an empty, private schema for the one-box Staff
pilot. A reviewed deployment must provide the one grant, account, box slot,
plan digest, quote, cost ceiling, effect ID, state lineage and time window.
The two runner logins and separate writer login must be dedicated to this
pilot. Give runners execute access to `claim` and give the writer execute
access to `reserve_create` and `finish`. Keep all three off the admission
table. Only the writer has provider write access.

1. A runner claims its turn using its database identity. The writer obtains
   that runner identity from the authenticated transport.
2. The writer checks the Staff grant, exact plan bytes, quote and backend.
   It commits `reserve_create` and receives an affirmative result before
   it can submit one provider create. An uncertain database or provider
   response keeps the permit spent. A new runner cannot spend it again.
3. The replacement looks up the original effect. The writer verifies the
   Linode ID and OpenTofu state against the admitted lineage, then records
   completion under the current claim. Recovery can continue after the
   create approval expires. Further provider writes need separate approval.

Run `test-admission.sql` only in a disposable PostgreSQL database after
`admission.sql`. It uses synthetic logins and grant data. Production
transport, credentials, deployment and provider calls are separate work.
