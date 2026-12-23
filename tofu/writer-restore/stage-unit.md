# Temporary staging unit

Disabled operator-host template only. Keep this verifier outside the temporary
package. No installer or launch command is supplied. Use the approved exclusive
maintenance interval, trusted host namespaces and unfiltered host procfs. The
deadline contract still requires independent external expiry, synchronized UTC,
suspend inhibition, reviewed code and dependency pins, and protected durable
storage. This check alone cannot prove those conditions.

* The trusted parent supplies the exact reviewed unit SHA256, entry SHA256 map
  and five previously recorded numeric UID/GID pairs. Use the template bytes unchanged
  at /etc/systemd/system/writerstage.service. The root-owned temporary directory
  /usr/libexec/writerstage contains only launch, owner, watch, broker, issuer and linode.
  Use mode 0644 for each worker entry and grant directory traversal to all five workers. No extended access ACLs or credentials may be present in these files. The reviewed launch wrapper calls stage_launch.supervise once and exits
  immediately on failure. It must receive its independently approved bindings
  without CLI parameters. Isolated Python modules must already be separately
  pinned. Keep the root launcher free of supplementary groups and extra FDs.
* After the manager reload, call admit(unit_sha256, entry_hashes, worker_uids, worker_gids)
  before the separately authorized start. Only literal True permits admission.
  Manager format differences, active jobs, unreadable process records, stale
  reloads or a nonempty hold directory stop the procedure. Never retry a start.
* Use five fresh temporary local accounts and same-name private groups.
  Require locked password status L, nologin or false, /nonexistent home,
  no supplementary groups and no other login routes. Never adopt a pre-existing
  identity. After stopping and masking the unit call stopped(worker_uids,
  worker_gids) while all accounts and the protected verifier remain available.
  Only after verified shutdown may the approved inverse remove the accounts
  and groups. Reserve all original IDs against reuse through final denial.
* After independently authorized shutdown and removal, require a persistent
  mask at the same fragment path pointing to /dev/null, removal of the temporary
  entry directory and a manager reload. Call removed(worker_uids, worker_gids, hold_sha256)
  with the original maps and the independent armed receipt digest. It checks
  effective denial without attempting another start. It requires an absent unit
  cgroup, no member anywhere in that subtree, no process using any recorded
  UID or GID, no account or group by name or number and the original durable hold.
  Missing evidence, including failures before the watchdog armed, requires
  separate reconciliation even when local removal succeeds. This result never
  proves provider retirement or authorizes release of a hold.
