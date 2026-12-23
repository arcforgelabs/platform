"""Run one pinned provider command inside the active watchdog's peer tree."""
from contextlib import ExitStack
import os
import subprocess
import time

import stage_deadline as deadline
from stage_native import require


def _stop(group, kill, events):
    try:
        leftover = not deadline._empty(events)
    finally:
        require(os.write(kill, b"1") == 1)
    end = time.monotonic() + 2
    while not deadline._empty(events):
        require(time.monotonic() < end)
        time.sleep(.01)
    require(deadline._read(group, "cgroup.procs") == b"" and not leftover)


def invoke(reader, args, env, timeout, *, show=False, saved=False):
    """Single-threaded root planner in supervisor, after the watch is armed."""
    require(len(os.listdir("/proc/self/task")) == 1 and 0 < timeout <= 120
            and args[0] in ("init", "plan", "show", "apply")
            and show is (args[0] == "show") and saved is (args[0] != "init"))
    with ExitStack() as stack:
        parent, _ = deadline._open_tree(stack)
        # Exclusive creation. Never adopt or kill an unknown/stale group.
        os.mkdir("planner", dir_fd=parent)
        stack.callback(os.rmdir, "planner", dir_fd=parent)
        group = deadline._keep(stack, os.open("planner", deadline._DIRECTORY, dir_fd=parent))
        deadline._trusted(os.fstat(group))
        kill = deadline._keep(stack, os.open("cgroup.kill", os.O_WRONLY | os.O_NOFOLLOW, dir_fd=group))
        events = deadline._keep(stack, os.open("cgroup.events", os.O_RDONLY | os.O_NOFOLLOW, dir_fd=group))
        require(deadline._empty(events))
        move = deadline._keep(stack, os.open("cgroup.procs", os.O_WRONLY | os.O_NOFOLLOW, dir_fd=group))

        def enter():
            # Called after fork, before exec. Never pass a cgroup fd to tofu.
            if os.write(move, b"0") != 1:
                os._exit(125)
            os.close(move)

        stack.callback(_stop, group, kill, events)
        result = subprocess.run([reader.core, *args], env=env, cwd=reader.cwd,
                                stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                stdout=subprocess.PIPE if show else subprocess.DEVNULL,
                                timeout=timeout, check=False, preexec_fn=enter,
                                pass_fds=(reader.fd,) if saved else ())
        require(result.returncode == 0)
        return result.stdout
