# One-window staging deadline

Disabled Linux operator-side source for the private staging workers. Never
put this service in the boot bundle or on the recovery host. No service,
privilege, provider access or restart is installed by this module.

## Packaging and service boundary

* Require LP64 Linux with libc timerfd, pidfds, a writable unified cgroup v2
  hierarchy supporting cgroup.kill, the host PID and cgroup namespaces, normal
  procfs visibility and Python 3.11 or newer. Mount the root of the unified tree
  at /sys/fs/cgroup without nested mounts. Deny suspension during the window.
  Require synchronized UTC before launch. The watchdog treats a discontinuous
  wall clock change as expiry.
* Provision a single root-owned system unit named writerstage.service in
  system.slice with Type=exec, Delegate=yes, no DelegateSubgroup,
  Restart=no, KillMode=control-group, KillSignal=SIGKILL, SendSIGKILL=yes,
  RuntimeMaxSec=1200s, LimitCORE=0, UMask=0077 and no stdout or stderr logging.
  Require service-manager support for these settings and verify effective
  placement before admitting work. Start the launcher alone at the unit root.
  It creates supervisor and peers, then enters supervisor before forking.
  The runtime cap is a
  fallback only. Maintain the independent external window expiry and manager
  supervision of launcher and watchdog failure. Never freeze or throttle the
  watchdog together with the workers.
* Install stage_deadline.py alongside the reviewed stage_ipc modules in the
  trusted isolated Python environment. Pin the interpreter, scripts, dependency
  tree and service configuration independently. The launcher and watchdog run
  as root in /system.slice/writerstage.service/supervisor. Provision one fresh
  sibling domain peers under that unit. No other tasks, subtree delegates,
  additional mounts, writable migration paths or service activation mechanisms
  for workers. Protect the unit and all ancestors against renaming and reuse.
  Worker descendants including provider subprocesses must stay under peers.
* Create /var/lib/writerstage-deadline once, root-owned mode 0700, on durable
  local storage with protected ancestors and rollback prevention. It must be
  empty, separate from the provider reservation, and never be auto-cleaned or
  replaced. Preserve records through reboot and failed attempts.

## Launcher contract

1. Approve the Window and Attempt independently. Set one absolute deadline in
   nanoseconds using CLOCK_MONOTONIC sampled before UTC, plus at most the
   remaining wall interval capped at 1200 seconds. Never recalculate it on
   reconnect. Use this identical deadline in all Pins. An invalid window or
   failed launch is terminal.
2. Under the trusted launcher, place each gated worker in peers before any
   untrusted work. Drop supplementary groups, all capabilities and privileges,
   set no_new_privs and use distinct fixed nonroot UIDs and GIDs. Exec exactly
   `/usr/bin/python3 -I -B /usr/libexec/writerstage/ROLE` with ROLE fixed to owner,
   watch, broker or issuer. Require protected root-owned regular scripts. Pin
   executable identities before launch and retain a separate pidfd for each
   live peer. A cmdline match alone cannot prove which code is executing.
   Leave all four waiting at a private startup barrier. After independent
   readiness, add only the fixed linode worker to the already watched peers
   subtree. Verify all five together before publishing armed. The retained
   cgroup.kill descriptor covers every later descendant, including Linode.
   Completion requires recursive emptiness and all five clean exit statuses.
   No transferred secrets
   or provider work before both deadline and independent watcher readiness.
3. From the single-threaded launcher, create a dedicated anonymous pipe with
   O_NONBLOCK and O_CLOEXEC, fork the watchdog as a sibling to the workers,
   and retain only its writer, the four pidfds, and safe standard descriptors
   in that child. The watchdog must never inherit a credential, staging channel
   or provider handle. Call `supervise(pins, ready_fd)` once in the child and
   exit zero only on literal True. No callbacks, IPC commands or reset path.
4. The parent closes its pipe writer, monitors the child using a pidfd and
   accepts exactly one compact sorted ASCII JSON line with keys deadline_ns,
   end and pin. Verify the SHA256 pin from window.check(attempt), exact end,
   and a positive integer watchdog deadline no later than the pinned deadline.
   It may be earlier because the watchdog clips again to remaining UTC. Check
   both clocks and child liveness before releasing the barrier. Keep startup
   bounded by the same two deadlines. On missing or ambiguous proof, unexpected
   watchdog exit, or any launcher failure, fail the entire unit immediately so
   the service manager kills remaining tasks. Never allow new workers to join.
   A single worker exit after startup leaves the other cleanup workers running
   under the watchdog. The launcher must remain alive through their retirement.

The watchdog fsyncs hold before readiness. It waits on absolute CLOCK_MONOTONIC
and CLOCK_REALTIME timers and recursive cgroup population. On timeout, timer
error, failed admission after opening the fixed kill file, or last exit, it
writes 1 to that pinned cgroup.kill. Missing access to the tree or an unverified
write requires manager shutdown. A submitted kill cannot prove immediate death
of a task blocked in the kernel. Only a subsequent populated 0 allows a durable
empty or cutoff-empty record. Unexpected failures may leave only hold. Only
normal verified emptiness before expiry returns True. No record releases the
hold or proves remote revocation, issuer shutdown elsewhere, signed evidence,
session denial or provider reconciliation. Never restart for missing evidence.

Run `python3 -B test-stage-deadline.py` on Linux. Fixtures use real timerfds
and a pipe in place of cgroup.kill. No service or privileged cgroup is exercised.
Live packaging, manager behavior and independent cutoff proof remain separate
admission requirements.
