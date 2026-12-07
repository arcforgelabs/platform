# Private Gateway addresses: pilot

This is the first part of [#564](https://github.com/arcforgelabs/platform/issues/564).
It adds one private alias per managed Gateway. The box ID address and the
widget, SSH and webhook names do not change. Renames, reuse, customer domains
and public websites are not part of this pilot.

## Open the pilot

Use a Deploy record. Apply the console database migration before enabling
the pilot. Set `address_pilot: true` on a selected Arc Forge sign-in box in
its customer file. The console lists **Gateway address** only for the
account Owner or an Admin who can manage that box.

The first valid request reserves the name. The console does not write to
Cloudflare. Use only the `agent-` prefix for this pilot; do not create
unrelated DNS records in this namespace. Before the first pilot, review
the zone's exact names under that prefix for existing uses.

## Set up a reserved address

1. An Arc Forge staff admin reads pending requests at
   `GET /api/staff/box-address-requests`. Check the account, box and name.
2. Check exact Cloudflare DNS and Access records for the name through the
   admitted route. If any existing record conflicts, stop. Do not take
   over or overwrite the record. Send a step-up `DELETE` to the same
   verification path with the requested name. This holds that name but lets
   the box request a different one.
3. Put the reserved label in that box's `address_alias` in reviewed source.
   Apply the host role and review the customer stack plan for the exact box.
   Use the existing operator apply route. The new name must share the old
   name's Access app and protected tunnel. Never open a direct Gateway port.
4. Verify the new HTTPS certificate, signed-in chat, unsigned and
   wrong-account denial, and the permanent address. Apply the console
   inventory with the matching alias if it is not current.
5. Record the checks in the Deploy issue. With the normal staff step-up,
   send `PUT /api/staff/high/box-address-requests/{box-id}` with
   `{"name":"agent-example"}`. The console shows a link only when this
   record matches the alias in its deployed inventory.

## Stop the pilot

Set `address_alias: null` in reviewed source. Apply the console inventory
first to hide the link. Apply the host role to remove the old allowed origin.
Then retire the alias DNS, tunnel and Access entries. Keep the explicit null
so later role runs keep only the permanent origin.
Keep the permanent address in service. Do not delete or recycle the
reservation in this pilot.
